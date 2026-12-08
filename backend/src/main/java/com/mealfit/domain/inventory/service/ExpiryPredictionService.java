package com.mealfit.domain.inventory.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.mealfit.domain.inventory.dto.*;
import com.mealfit.domain.inventory.entity.*;
import com.mealfit.domain.inventory.repository.*;
import com.mealfit.domain.recipe.repository.IngredientStandardRepository;
import com.mealfit.global.exception.*;
import java.time.*;
import java.text.Normalizer;
import java.util.*;
import java.util.function.Supplier;
import org.springframework.beans.factory.annotation.*;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

@Service @Transactional(readOnly=true)
public class ExpiryPredictionService {
    private final InventoryLotRepository lots;
    private final InventoryExpiryEventRepository events;
    private final IngredientStandardRepository standards;
    private final ExpiryProposalTokens tokens;
    private final ObjectMapper json;
    private final RestClient ai;
    private final boolean enabled;
    private final String referenceVersion;
    private static final ZoneId ZONE=ZoneId.of("Asia/Seoul");
    public record Request(Long lotId, String foodState, Double storageTemperatureC,
                          Boolean continuousStorageConfirmed, Boolean storageStartConfirmed,
                          String ingredientName, StorageLocation storageLocation, LocalDate stockedOn) {}
    public record SourceReference(String title, String publisher, String url, String checkedOn, String usage) {}
    public record AiResponse(Boolean predictable, Integer recommendedMinDays, Integer recommendedMaxDays,
            LocalDate recommendedDate, String referenceVersion, String ruleId, String periodAnchor,
            String source, Boolean requiresConfirmation, List<SourceReference> sourceReferences,
            List<String> conditions, List<String> limitations, String reasonCode, String message, String guidanceType) {}
    public record Response(boolean predictable, Integer recommendedMinDays, Integer recommendedMaxDays,
            LocalDate recommendedDate, String referenceVersion, String ruleId, String source,
            boolean requiresConfirmation, List<SourceReference> sourceReferences, List<String> conditions,
            List<String> limitations, String proposalToken, LocalDate asOfDate, boolean recommendationPast,
            String reasonCode, String message, String guidanceType) {}

    // 기존 AI 클라이언트와 표준 사전을 읽기 전용으로 재사용함.
    public ExpiryPredictionService(InventoryLotRepository lots, InventoryExpiryEventRepository events,
            IngredientStandardRepository standards, ExpiryProposalTokens tokens, ObjectMapper json,
            @Qualifier("aiRestClient") RestClient ai,
            @Value("${inventory.expiry.enabled:true}") boolean enabled,
            @Value("${inventory.expiry.reference-version:storage-rules-20261202-v2}") String referenceVersion) {
        this.lots=lots; this.events=events; this.standards=standards; this.tokens=tokens;
        this.json=json; this.ai=ai; this.enabled=enabled; this.referenceVersion=referenceVersion;
    }

    // 조회만 수행하고 입고일·기한·이력을 저장하지 않음.
    public Response predict(Long user, Request request) {
        if(request==null) throw new BusinessException(ErrorCode.EXPIRY_INVALID);
        if(request.lotId()==null) return previewStockIn(user,request.ingredientName(),request.storageLocation(),request.stockedOn());
        InventoryLot lot=lots.findByIdAndUserId(request.lotId(),user)
                .orElseThrow(()->new BusinessException(ErrorCode.INVENTORY_NOT_FOUND));
        validateTarget(lot);
        if (!enabled || referenceVersion.isBlank()) throw new BusinessException(ErrorCode.EXPIRY_UNAVAILABLE);
        LocalDate today=LocalDate.now(ZONE);
        validateConditions(lot.getStockedOn(),lot.getIsOpened(),lot.getOpenedDate(),today);
        if (lot.getStockedOn()==null || lot.getIsOpened()==null)
            return manual(today,"MISSING_CONDITIONS","실제 입고일과 개봉 상태를 먼저 저장해 주세요.");
        var matches=standards.findAllByOrderByIdAsc().stream()
                .filter(s->normalize(s.getName()).equals(normalize(lot.getIngredientName()))).toList();
        // 넓은 별칭으로 생/조리·부위를 잘못 확정하지 않고 표준명 완전 일치만 사용함.
        if (matches.size()!=1) return manual(today,"UNSUPPORTED_INGREDIENT","표준표의 정확한 재료명이 아니므로 직접 입력해 주세요.");
        var standard=matches.getFirst();
        Map<String,Object> body=new LinkedHashMap<>();
        body.put("ingredientId",standard.getId()); body.put("ingredientName",standard.getName());
        body.put("stockedOn",lot.getStockedOn().toString()); body.put("asOfDate",today.toString());
        body.put("isOpened",lot.getIsOpened()); body.put("openedDate",lot.getOpenedDate()==null?null:lot.getOpenedDate().toString());
        body.put("storageLocation",lot.getStorageLocation().name()); body.put("hasUserExpiry",false);
        body.put("hasComplexStorageHistory",hasComplexHistory(user,lot.getId()));
        body.put("foodState",request.foodState()); body.put("storageTemperatureC",request.storageTemperatureC());
        body.put("continuousStorageConfirmed",request.continuousStorageConfirmed());
        body.put("storageStartConfirmed",request.storageStartConfirmed());
        AiResponse result;
        try { result=ai.post().uri("/ai/expiry/predict").body(body).retrieve().body(AiResponse.class); }
        catch (org.springframework.web.client.RestClientResponseException e) {
            if (e.getStatusCode().value()==422) throw new BusinessException(ErrorCode.EXPIRY_INVALID);
            throw new BusinessException(ErrorCode.EXPIRY_UNAVAILABLE);
        } catch (RestClientException e) {
            for(Throwable cause=e;cause!=null;cause=cause.getCause())
                if (cause instanceof java.net.SocketTimeoutException || cause instanceof java.net.http.HttpTimeoutException)
                    throw new BusinessException(ErrorCode.EXPIRY_TIMEOUT);
            throw new BusinessException(ErrorCode.EXPIRY_UNAVAILABLE);
        }
        if (result==null || !"RULE_BASED".equals(result.source()) || !referenceVersion.equals(result.referenceVersion())
                || result.predictable()==null) throw new BusinessException(ErrorCode.EXPIRY_BAD_RESPONSE);
        if (!result.predictable()) return guidance(today,result);
        if (hasComplexHistory(user,lot.getId()) || !Boolean.TRUE.equals(request.continuousStorageConfirmed())
                || !Boolean.TRUE.equals(request.storageStartConfirmed()) || request.storageTemperatureC()==null
                || !Double.isFinite(request.storageTemperatureC()) || result.recommendedMinDays()==null || result.recommendedMaxDays()==null
                || result.recommendedMinDays()<=0 || result.recommendedMaxDays()<result.recommendedMinDays()
                || result.recommendedMaxDays()>3650 || result.ruleId()==null || result.ruleId().isBlank()
                || !"STOCKED_ON_COLD_STORAGE_START".equals(result.periodAnchor())
                || !Boolean.TRUE.equals(result.requiresConfirmation()) || result.sourceReferences()==null
                || result.sourceReferences().isEmpty() || result.sourceReferences().stream().anyMatch(r->!trustedSource(r))
                || result.conditions()==null || result.conditions().isEmpty() || result.limitations()==null
                || result.limitations().isEmpty() || !lot.getStockedOn().plusDays(result.recommendedMinDays()).equals(result.recommendedDate()))
            throw new BusinessException(ErrorCode.EXPIRY_BAD_RESPONSE);
        String evidence;
        try { evidence=json.writeValueAsString(Map.of("context",body,"rule",result)); }
        catch(Exception e) { throw new BusinessException(ErrorCode.EXPIRY_BAD_RESPONSE); }
        var proposal=new ExpiryProposalTokens.Proposal(UUID.randomUUID().toString(),user,lot.getId(),
                snapshot(lot),lot.getConditionVersion(),result.recommendedDate(),referenceVersion,result.ruleId(),
                result.recommendedMinDays(),result.recommendedMaxDays(),evidence,today,Instant.now().getEpochSecond()+300);
        return new Response(true,result.recommendedMinDays(),result.recommendedMaxDays(),result.recommendedDate(),
                referenceVersion,result.ruleId(),"RULE_BASED",true,result.sourceReferences(),result.conditions(),
                result.limitations(),tokens.issue(proposal),today,result.recommendedDate().isBefore(today),null,null,"DURATION");
    }

    // 신규 입고 전 조회는 표준명·보관 방법·입고일만 서명하며 DB를 쓰지 않음.
    @Transactional(propagation=Propagation.NOT_SUPPORTED)
    public Response previewStockIn(Long user,String name,StorageLocation storage,LocalDate stocked) {
        LocalDate today=LocalDate.now(ZONE);
        if(!enabled) throw new BusinessException(ErrorCode.EXPIRY_UNAVAILABLE);
        if(name==null || name.isBlank() || storage==null || stocked==null)
            return manual(today,"MISSING_CONDITIONS","권장 보관 정보가 없어 소비기한을 직접 입력해 주세요.");
        if(stocked.isAfter(today)) throw new BusinessException(ErrorCode.EXPIRY_INVALID);
        var matches=standards.findAllByOrderByIdAsc().stream().filter(s->normalize(s.getName()).equals(normalize(name))).toList();
        if(matches.size()!=1) return manual(today,"UNSUPPORTED_INGREDIENT","권장 보관 정보가 없어 소비기한을 직접 입력해 주세요.");
        var standard=matches.getFirst();
        var body=Map.of("purpose","STOCK_IN","ingredientId",standard.getId(),"ingredientName",standard.getName(),
                "storageLocation",storage.name(),"stockedOn",stocked.toString(),"asOfDate",today.toString());
        AiResponse result;
        try { result=ai.post().uri("/ai/expiry/predict").body(body).retrieve().body(AiResponse.class); }
        catch(RestClientException e) { throw new BusinessException(ErrorCode.EXPIRY_UNAVAILABLE); }
        if(result==null || result.predictable()==null || !"RULE_BASED".equals(result.source())
                || !referenceVersion.equals(result.referenceVersion())) throw new BusinessException(ErrorCode.EXPIRY_BAD_RESPONSE);
        if(!result.predictable()) return guidance(today,result);
        if(result.recommendedMinDays()==null || result.recommendedMaxDays()==null || result.recommendedMinDays()<=0
                || result.recommendedMaxDays()<result.recommendedMinDays() || result.recommendedMaxDays()>3650
                || !stocked.plusDays(result.recommendedMinDays()).equals(result.recommendedDate())
                || result.ruleId()==null || result.ruleId().isBlank() || !Boolean.TRUE.equals(result.requiresConfirmation())
                || !"STOCKED_ON_COLD_STORAGE_START".equals(result.periodAnchor())
                || result.sourceReferences()==null || result.sourceReferences().isEmpty()
                || result.sourceReferences().stream().anyMatch(r->!trustedSource(r))
                || result.conditions()==null || result.conditions().isEmpty() || result.limitations()==null || result.limitations().isEmpty())
            throw new BusinessException(ErrorCode.EXPIRY_BAD_RESPONSE);
        String evidence;
        try { evidence=json.writeValueAsString(Map.of("purpose","STOCK_IN","rule",result)); }
        catch(Exception e) { throw new BusinessException(ErrorCode.EXPIRY_BAD_RESPONSE); }
        var p=new ExpiryProposalTokens.Proposal(UUID.randomUUID().toString(),user,null,stockInSnapshot(name,storage,stocked),0,
                result.recommendedDate(),referenceVersion,result.ruleId(),result.recommendedMinDays(),result.recommendedMaxDays(),
                evidence,today,Instant.now().getEpochSecond()+300);
        return new Response(true,p.minDays(),p.maxDays(),p.date(),referenceVersion,p.ruleId(),"RULE_BASED",true,
                result.sourceReferences(),result.conditions(),result.limitations(),tokens.issue(p),today,p.date().isBefore(today),null,null,"DURATION");
    }

    // 입고 저장과 같은 트랜잭션에서 기준표를 다시 조회하고 수락·이력을 함께 확정함.
    // prepared는 잠금 전에 미리 조회한 기준표 결과(또는 그때의 오류)이며, 없으면 여기서 조회함.
    public void acceptStockIn(Long user,InventoryLot lot,StockInRequest request,Supplier<Response> prepared) {
        var p=tokens.verify(request.acceptedExpiryProposalToken());
        if(!Objects.equals(p.userId(),user) || p.lotId()!=null || request.expiryDate()!=null
                || Boolean.TRUE.equals(request.isOpened()) || request.openedDate()!=null
                || !p.conditions().equals(stockInSnapshot(lot.getIngredientName(),lot.getStorageLocation(),lot.getStockedOn())))
            throw new BusinessException(ErrorCode.EXPIRY_CONFLICT);
        var current=prepared!=null ? prepared.get()
                : previewStockIn(user,lot.getIngredientName(),lot.getStorageLocation(),lot.getStockedOn());
        if(!current.predictable() || !p.referenceVersion().equals(current.referenceVersion())
                || !p.ruleId().equals(current.ruleId()) || !p.date().equals(current.recommendedDate())
                || p.minDays()!=current.recommendedMinDays() || p.maxDays()!=current.recommendedMaxDays())
            throw new BusinessException(ErrorCode.EXPIRY_CONFLICT);
        // 같은 제안을 다른 요청 키로 재사용해도 사용자 행 잠금 아래에서 거부함.
        if(events.existsByUserIdAndProposalId(user,p.id())) throw new BusinessException(ErrorCode.EXPIRY_CONFLICT);
        String before=snapshot(lot);
        lot.acceptExpiryPrediction(p.date(),p.referenceVersion());
        events.save(new InventoryExpiryEvent(user,lot.getId(),"PREDICTION_ACCEPTED",p.id(),before,p.evidence()));
    }

    // 입고 전 제안은 이름·보관 방법·입고일을 고정하고 수량·메모와 분리함.
    private String stockInSnapshot(String name,StorageLocation storage,LocalDate stocked) {
        try { return json.writeValueAsString(Arrays.asList(normalize(name.trim()),storage,stocked)); }
        catch(Exception e) { throw new BusinessException(ErrorCode.EXPIRY_INVALID); }
    }

    // 지원하지 않는 조건은 날짜와 서명 없이 수동 입력으로 안내함.
    private Response manual(LocalDate today,String reason,String message) {
        return new Response(false,null,null,null,referenceVersion,null,"RULE_BASED",true,List.of(),List.of(),
                List.of("포장에 표시된 기한을 우선하며 실제 안전성을 보장하지 않습니다."),null,today,false,reason,message,"MANUAL_INPUT");
    }

    // 날짜 없는59종별 안내도 검증한 출처·조건과 함께 화면에 전달함.
    private Response guidance(LocalDate today,AiResponse result) {
        var sources=result.sourceReferences()==null?List.<SourceReference>of():result.sourceReferences();
        if(sources.stream().anyMatch(r->!trustedSource(r))) throw new BusinessException(ErrorCode.EXPIRY_BAD_RESPONSE);
        return new Response(false,null,null,null,referenceVersion,null,"RULE_BASED",true,sources,
                result.conditions()==null?List.of():result.conditions(),result.limitations()==null?List.of():result.limitations(),
                null,today,false,result.reasonCode(),result.message(),result.guidanceType()==null?"MANUAL_INPUT":result.guidanceType());
    }

    // 실행 가능한 외부 링크는 기준표에서 사용하는 공공기관 HTTPS 주소만 허용함.
    private boolean trustedSource(SourceReference source) {
        if(source==null || source.title()==null || source.publisher()==null || source.checkedOn()==null) return false;
        try {
            var uri=java.net.URI.create(source.url());
            return "https".equals(uri.getScheme()) && uri.getUserInfo()==null && uri.getPort()==-1
                    && Set.of("www.foodsafety.gov","ask.fsis.usda.gov","www.foodsafetykorea.go.kr","www.rda.go.kr","www.fsis.usda.gov","www.nongsaro.go.kr","www.mfds.go.kr","www.aces.edu","www.cdc.gov").contains(uri.getHost());
        } catch(Exception e) { return false; }
    }

    // 최초 미입력 조건 보완은 허용하되 이후 보관·개봉·입고일 변경은 복합 이력으로 보류함.
    private boolean hasComplexHistory(Long user,Long lot) {
        for(var event:events.findByUserIdAndLotIdOrderByIdDesc(user,lot)) {
            if(!"CONDITIONS_CHANGED".equals(event.getEventType())) continue;
            try {
                var before=json.readTree(event.getBeforeState()); var after=json.readTree(event.getAfterState());
                if(!before.isArray() || !after.isArray() || before.size()<5 || after.size()<5) return true;
                if(!before.get(1).equals(after.get(1))) return true;
                for(int i:new int[]{2,3,4}) if(!before.get(i).isNull() && !before.get(i).equals(after.get(i))) return true;
            } catch(Exception e) { return true; }
        }
        return false;
    }

    // 동일 트랜잭션에서 서명·사용자·조건·표 버전을 재검증하고 한 번만 수락함.
    public void accept(Long user, InventoryLot lot, String token) {
        var p=tokens.verify(token);
        if (!Objects.equals(p.userId(),user) || !Objects.equals(p.lotId(),lot.getId()))
            throw new BusinessException(ErrorCode.EXPIRY_CONFLICT);
        if (events.existsByUserIdAndLotIdAndProposalId(user,lot.getId(),p.id())) return;
        validateTarget(lot);
        if (!enabled || !referenceVersion.equals(p.referenceVersion()) || p.conditionVersion()!=lot.getConditionVersion()
                || !p.conditions().equals(snapshot(lot)) || hasComplexHistory(user,lot.getId()))
            throw new BusinessException(ErrorCode.EXPIRY_CONFLICT);
        String before=snapshot(lot);
        lot.acceptExpiryPrediction(p.date(),p.referenceVersion());
        events.save(new InventoryExpiryEvent(user,lot.getId(),"PREDICTION_ACCEPTED",p.id(),before,p.evidence()));
    }

    // 재고가 활성 상태이며 사용자 기한이 없을 때만 예측을 허용함.
    private void validateTarget(InventoryLot lot) {
        if (lot.getStatus()!=LotStatus.ACTIVE || lot.getExpiryDate()!=null)
            throw new BusinessException(ErrorCode.EXPIRY_CONFLICT);
    }

    // 실제 입고일과 개봉일의 시간 순서를 검사함.
    public static void validateConditions(LocalDate stocked, Boolean opened, LocalDate openedOn, LocalDate today) {
        if ((stocked!=null && stocked.isAfter(today))
                || (Boolean.TRUE.equals(opened) && (stocked==null || openedOn==null))
                || (openedOn!=null && (!Boolean.TRUE.equals(opened) || stocked==null
                    || openedOn.isBefore(stocked) || openedOn.isAfter(today))))
            throw new BusinessException(ErrorCode.EXPIRY_INVALID);
    }

    // 유니코드·공백 차이만 정규화하고 부분 문자열은 매핑하지 않음.
    private static String normalize(String text) {
        return Normalizer.normalize(text,Normalizer.Form.NFKC).replaceAll("\\s+","").toLowerCase(Locale.ROOT);
    }

    // 서명과 이력에 필요한 조건만 직렬화하며 메모·개인정보는 포함하지 않음.
    public String snapshot(InventoryLot lot) {
        try {
            return json.writeValueAsString(Arrays.asList(lot.getIngredientName(),lot.getStorageLocation(),
                    lot.getStockedOn(),lot.getIsOpened(),lot.getOpenedDate(),lot.getStockInSource(),
                    lot.getExpiryDate(),lot.getConditionVersion(),lot.getPredictedExpiryDate(),lot.getExpiryModelVersion()));
        } catch (Exception e) { throw new BusinessException(ErrorCode.EXPIRY_INVALID); }
    }

    // 조건 또는 사용자 기한이 달라진 경우에만 전용 이력을 남김.
    public void recordChange(Long user, InventoryLot lot, String before) {
        String after=snapshot(lot);
        if (!before.equals(after)) events.save(new InventoryExpiryEvent(user,lot.getId(),"CONDITIONS_CHANGED",null,before,after));
    }

    // 본인 로트의 조건·예측 수락 이력만 조회함.
    public List<InventoryExpiryEvent> history(Long user, Long lotId) {
        lots.findByIdAndUserId(lotId,user).orElseThrow(()->new BusinessException(ErrorCode.INVENTORY_NOT_FOUND));
        return events.findByUserIdAndLotIdOrderByIdDesc(user,lotId);
    }
}
