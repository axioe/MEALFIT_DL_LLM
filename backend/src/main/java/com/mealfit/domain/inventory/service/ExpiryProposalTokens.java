package com.mealfit.domain.inventory.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.mealfit.global.exception.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.*;
import java.util.Base64;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

@Component
public class ExpiryProposalTokens {
    private final ObjectMapper json;
    private final byte[] secret;
    private final Clock clock;
    public record Proposal(String id, Long userId, Long lotId, String conditions,
                           long conditionVersion, LocalDate date, String referenceVersion, String ruleId,
                           int minDays, int maxDays, String evidence, LocalDate asOfDate, long expiresAt) {}

    // 별도 서명 키만 사용하며 JWT 키와 사용자 비밀값을 재사용하지 않음.
    @org.springframework.beans.factory.annotation.Autowired
    public ExpiryProposalTokens(ObjectMapper json, @Value("${inventory.expiry.proposal-secret:}") String key) {
        this(json, key, Clock.systemUTC());
    }

    // 시간 경계 테스트에 고정 시계를 주입함.
    public ExpiryProposalTokens(ObjectMapper json, String key, Clock clock) {
        this.json=json; this.clock=clock;
        // 단일 로컬 실행은 프로세스 전용 난수 키를 사용하며 재시작 시 기존 제안은 만료됨.
        if (key.isBlank()) { this.secret=new byte[32]; new java.security.SecureRandom().nextBytes(this.secret); }
        else this.secret=key.getBytes(StandardCharsets.UTF_8);
    }

    // 유효기간 5분의 사용자·로트·조건별 서명 제안을 발급함.
    public String issue(Proposal proposal) {
        try {
            String body=Base64.getUrlEncoder().withoutPadding().encodeToString(json.writeValueAsBytes(proposal));
            return body + "." + Base64.getUrlEncoder().withoutPadding().encodeToString(sign(body));
        } catch (BusinessException e) { throw e;
        } catch (Exception e) { throw new BusinessException(ErrorCode.EXPIRY_UNAVAILABLE); }
    }

    // 변조·만료·과대 입력을 저장 전에 거부함.
    public Proposal verify(String token) {
        try {
            if (token == null || token.length()>8192) throw new IllegalArgumentException();
            String[] parts=token.split("\\.", -1);
            if (parts.length!=2 || !MessageDigest.isEqual(sign(parts[0]), Base64.getUrlDecoder().decode(parts[1])))
                throw new IllegalArgumentException();
            Proposal result=json.readValue(Base64.getUrlDecoder().decode(parts[0]), Proposal.class);
            if (result.expiresAt()<=clock.instant().getEpochSecond()
                    || result.expiresAt()>clock.instant().getEpochSecond()+300
                    || !result.asOfDate().equals(LocalDate.now(clock.withZone(ZoneId.of("Asia/Seoul")))))
                throw new IllegalArgumentException();
            return result;
        } catch (BusinessException e) { throw e;
        } catch (Exception e) { throw new BusinessException(ErrorCode.EXPIRY_CONFLICT); }
    }

    // 명시적으로 설정한 전용 키가 너무 짧으면 서명과 수락을 거부함.
    private byte[] sign(String body) throws Exception {
        if (secret.length<32) throw new BusinessException(ErrorCode.EXPIRY_UNAVAILABLE);
        Mac mac=Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(secret,"HmacSHA256"));
        return mac.doFinal(body.getBytes(StandardCharsets.UTF_8));
    }
}
