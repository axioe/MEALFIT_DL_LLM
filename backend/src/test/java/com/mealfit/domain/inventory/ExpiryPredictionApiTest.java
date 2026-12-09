package com.mealfit.domain.inventory;

import com.fasterxml.jackson.databind.*;
import com.mealfit.support.*;
import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.*;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.*;
import org.springframework.test.web.servlet.MockMvc;
import static org.assertj.core.api.Assertions.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@SpringBootTest(properties={"inventory.expiry.enabled=true", "inventory.expiry.reference-version=storage-rules-20261202-v2",
    "inventory.expiry.proposal-secret=test-only-key-with-at-least-32-bytes-for-expiry", "mealfit.ai.read-timeout=1s"})
@AutoConfigureMockMvc @ActiveProfiles("test")
class ExpiryPredictionApiTest {
    static final long USER=88519;
    static final String LOTS="/api/v1/inventory/lots";
    static final String PREDICT="/api/v1/inventory/expiry-predictions";
    static final AtomicReference<String> output=new AtomicReference<>();
    static final AtomicReference<String> received=new AtomicReference<>();
    static final java.util.concurrent.atomic.AtomicInteger aiStatus=new java.util.concurrent.atomic.AtomicInteger(200);
    static final java.util.concurrent.atomic.AtomicInteger delayMs=new java.util.concurrent.atomic.AtomicInteger(0);
    static HttpServer server;
    @Autowired MockMvc mvc;
    @Autowired ObjectMapper json;
    @Autowired JdbcTemplate jdbc;
    TestUserFixture fixture;
    @org.springframework.test.context.bean.override.mockito.MockitoSpyBean
    com.mealfit.domain.inventory.service.ExpiryPredictionService predictions;

    // 외부 AI 없이 실제 HTTP 클라이언트의 요청과 응답 계약을 검증함.
    @DynamicPropertySource static void configure(DynamicPropertyRegistry registry) throws Exception {
        server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        server.createContext("/ai/expiry/predict", exchange->{
            received.set(new String(exchange.getRequestBody().readAllBytes(),StandardCharsets.UTF_8));
            int responseStatus=aiStatus.get();
            byte[] data=output.get().getBytes(StandardCharsets.UTF_8);
            try { Thread.sleep(delayMs.get()); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }

            exchange.getResponseHeaders().set("Content-Type","application/json");
            exchange.sendResponseHeaders(responseStatus,data.length);
            exchange.getResponseBody().write(data); exchange.close();
        });
        server.start();
        registry.add("mealfit.ai.base-url",()->"http://127.0.0.1:"+server.getAddress().getPort());
        if (System.getenv("PG_TEST_URL")!=null) {
            registry.add("spring.datasource.url",()->System.getenv("PG_TEST_URL"));
            registry.add("spring.datasource.username",()->System.getenv("PG_TEST_USERNAME"));
            registry.add("spring.datasource.password",()->System.getenv("PG_TEST_PASSWORD"));
            registry.add("spring.datasource.driver-class-name",()->"org.postgresql.Driver");
        }
    }

    // 개인 DB와 무관한 테스트 프로필에서만 회원을 준비함.
    @BeforeEach void setup() {
        fixture=TestUserFixture.create(jdbc,USER);
        output.set("""
            {"predictable":true,"recommendedMinDays":1,"recommendedMaxDays":2,
             "recommendedDate":"%s","referenceVersion":"storage-rules-20261202-v2","ruleId":"refrigerated-raw-11",
             "periodAnchor":"STOCKED_ON_COLD_STORAGE_START","source":"RULE_BASED","requiresConfirmation":true,
             "sourceReferences":[{"title":"Cold Food Storage Chart","publisher":"FoodSafety.gov",
                "url":"https://www.foodsafety.gov/food-safety-charts/cold-food-storage-charts","checkedOn":"2026-12-02"}],
             "conditions":["구입 후 즉시 0~4°C 연속 냉장"],"limitations":["실제 안전성을 보장하지 않음"]}
            """.formatted(today()));
        received.set(null); aiStatus.set(200); delayMs.set(0);
    }

    // 이번 격리 테스트 자료만 정리함.
    @AfterEach void cleanup() {
        jdbc.update("delete from inventory_batch_requests where user_id=?",USER);
        jdbc.update("delete from inventory_expiry_events where user_id=?",USER);
        jdbc.update("delete from inventory_transactions where user_id=?",USER);
        jdbc.update("delete from inventory_lots where user_id=?",USER);
        fixture.close();
    }

    // 임시 HTTP 서버를 닫아 반복 실행에 포트를 남기지 않음.
    @AfterAll static void stop() { if(server!=null) server.stop(0); }

    // 제안은 저장하지 않고 수락 후 별도 날짜·출처·이력이 재조회되는지 확인함.
    @Test void proposeAcceptReadAndReplay() throws Exception {
        long id=create("닭가슴살",null);
        var proposal=propose(id);
        assertThat(proposal.get("recommendedDate").asText()).isEqualTo(today().toString());
        assertThat(proposal.get("recommendedMaxDays").asInt()).isEqualTo(2);
        assertThat(jdbc.queryForObject("select count(*) from inventory_expiry_events where lot_id=?",Integer.class,id)).isZero();
        assertThat(jdbc.queryForObject("select predicted_expiry_date from inventory_lots where id=?",java.sql.Date.class,id)).isNull();
        String token=proposal.get("proposalToken").asText();
        accept(id,token,200); accept(id,token,200);
        assertThat(jdbc.queryForObject("select count(*) from inventory_expiry_events where lot_id=?",Integer.class,id)).isEqualTo(1);
        assertThat(jdbc.queryForObject("select expiry_date from inventory_lots where id=?",java.sql.Date.class,id)).isNull();
        mvc.perform(get(LOTS).with(TestJwt.user(USER))).andExpect(status().isOk())
            .andExpect(jsonPath("$.groups[0].lots[0].expirySource").value("PREDICTED"))
            .andExpect(jsonPath("$.groups[0].lots[0].expirationStatus").value("UNKNOWN"));
        assertThat(received.get()).doesNotContain("userId", "memo", "email");
    }

    // 조건 변경·사용자 기한 입력 후 이전 제안의 수락을 차단함.
    @Test void changedConditionsInvalidateProposal() throws Exception {
        long id=create("닭가슴살",null);
        String token=propose(id).get("proposalToken").asText();
        patchBody(id,Map.of("action","ADJUST","storageLocation","FREEZER"),200);
        accept(id,token,409);
        patchBody(id,Map.of("action","ADJUST","expiryDate",today().plusDays(7).toString()),200);
        mvc.perform(post(PREDICT).with(TestJwt.user(USER)).contentType(MediaType.APPLICATION_JSON)
            .content(json.writeValueAsString(Map.of("lotId",id,"foodState","RAW_FRESH","storageTemperatureC",4,"continuousStorageConfirmed",true,"storageStartConfirmed",true)))).andExpect(status().isConflict());
    }

    // 개봉 조건이 변경되면 재예측을 제안하되 기존 날짜를 자동 갱신하지 않음.
    @Test void openingKeepsAgeAndMarksReview() throws Exception {
        long id=create("닭가슴살",null);
        String token=propose(id).get("proposalToken").asText();
        accept(id,token,200);
        patchBody(id,Map.of("action","ADJUST","isOpened",true,"openedDate",today().toString()),200);
        assertThat(jdbc.queryForObject("select stocked_on from inventory_lots where id=?",java.sql.Date.class,id).toLocalDate()).isEqualTo(today().minusDays(1));
        mvc.perform(get(LOTS).with(TestJwt.user(USER))).andExpect(jsonPath("$.groups[0].lots[0].expiryReviewRequired").value(true));
        mvc.perform(get(LOTS+"/"+id+"/expiry-events").with(TestJwt.user(USER))).andExpect(status().isOk())
            .andExpect(jsonPath("$.length()").value(2));
    }

    // 타인 로트·변조 토큰·변경 필드 동시 수락을 차단함.
    @Test void ownershipTamperAndMixedMutation() throws Exception {
        long id=create("닭가슴살",null);
        String token=propose(id).get("proposalToken").asText();
        mvc.perform(post(PREDICT).with(TestJwt.user(1L)).contentType(MediaType.APPLICATION_JSON)
            .content(json.writeValueAsString(Map.of("lotId",id,"foodState","RAW_FRESH","storageTemperatureC",4,"continuousStorageConfirmed",true,"storageStartConfirmed",true)))).andExpect(status().isNotFound());
        accept(id,token+"x",409);
        patchBody(id,Map.of("action","ADJUST","acceptedExpiryProposalToken",token,"quantity",9),422);
    }

    // 미등록 재료·입력 기한·잘못된 날짜는 예측 요청 전에 보류함.
    @Test void unsupportedAndUserExpiry() throws Exception {
        long id=create("미등록테스트재료",null);
        mvc.perform(post(PREDICT).with(TestJwt.user(USER)).contentType(MediaType.APPLICATION_JSON)
            .content(json.writeValueAsString(Map.of("lotId",id,"foodState","RAW_FRESH","storageTemperatureC",4,"continuousStorageConfirmed",true,"storageStartConfirmed",true)))).andExpect(status().isOk()).andExpect(jsonPath("$.predictable").value(false));
        long manual=create("닭가슴살",today().plusDays(10));
        mvc.perform(post(PREDICT).with(TestJwt.user(USER)).contentType(MediaType.APPLICATION_JSON)
            .content(json.writeValueAsString(Map.of("lotId",manual)))).andExpect(status().isConflict());
        assertThat(received.get()).isNull();
    }

    // AI의 역전·누락·다른 모델 응답을 저장 없이 거부함.
    @Test void badAiResponseDoesNotWrite() throws Exception {
        long id=create("닭가슴살",null);
        output.set("{\"predictable\":true,\"q20Days\":10,\"q50Days\":2}");
        mvc.perform(post(PREDICT).with(TestJwt.user(USER)).contentType(MediaType.APPLICATION_JSON)
            .content(json.writeValueAsString(Map.of("lotId",id,"foodState","RAW_FRESH","storageTemperatureC",4,"continuousStorageConfirmed",true,"storageStartConfirmed",true)))).andExpect(status().isBadGateway());
        assertThat(jdbc.queryForObject("select count(*) from inventory_expiry_events where lot_id=?",Integer.class,id)).isZero();
    }

    // 모델 장애·미지원·시간 초과에서도 기존 수동 입고를 유지함.
    @Test void aiErrorsDoNotBlockManualStock() throws Exception {
        long id=create("닭가슴살",null);
        for(int code:new int[]{503,422}) {
            aiStatus.set(code);
            mvc.perform(post(PREDICT).with(TestJwt.user(USER)).contentType(MediaType.APPLICATION_JSON)
                .content(json.writeValueAsString(Map.of("lotId",id,"foodState","RAW_FRESH","storageTemperatureC",4,"continuousStorageConfirmed",true,"storageStartConfirmed",true))))
                .andExpect(status().is(code==422?422:503));
        }
        aiStatus.set(200); delayMs.set(1300);
        mvc.perform(post(PREDICT).with(TestJwt.user(USER)).contentType(MediaType.APPLICATION_JSON)
            .content(json.writeValueAsString(Map.of("lotId",id,"foodState","RAW_FRESH","storageTemperatureC",4,"continuousStorageConfirmed",true,"storageStartConfirmed",true)))).andExpect(status().isGatewayTimeout());
        create("감자",null);
    }

    // 동일 서명 제안의 동시 수락도 이력을 한 번만 저장함.
    @Test void concurrentAcceptIsIdempotent() throws Exception {
        long id=create("닭가슴살",null);
        String token=propose(id).get("proposalToken").asText();
        try(var executor=Executors.newFixedThreadPool(2)) {
            var first=executor.submit(()->{ accept(id,token,200); return true; });
            var second=executor.submit(()->{ accept(id,token,200); return true; });
            first.get(15,TimeUnit.SECONDS); second.get(15,TimeUnit.SECONDS);
        }
        assertThat(jdbc.queryForObject("select count(*) from inventory_expiry_events where lot_id=?",Integer.class,id)).isEqualTo(1);
    }

    // 조건 변경 후 다시 냉장해도 경과 이력을 초기화하지 않음.
    @Test void changedHistoryIsSentAndUnsupportedResponseHasNoToken() throws Exception {
        long id=create("닭가슴살",null);
        patchBody(id,Map.of("action","ADJUST","storageLocation","FREEZER"),200);
        patchBody(id,Map.of("action","ADJUST","storageLocation","FRIDGE"),200);
        output.set("{\"predictable\":false,\"source\":\"RULE_BASED\",\"referenceVersion\":\"storage-rules-20261202-v2\",\"reasonCode\":\"COMPLEX_HISTORY\",\"message\":\"직접 입력 필요\"}");
        var result=propose(id);
        assertThat(result.get("predictable").asBoolean()).isFalse();
        assertThat(result.path("proposalToken").isMissingNode() || result.path("proposalToken").isNull()).isTrue();
        assertThat(json.readTree(received.get()).get("hasComplexStorageHistory").asBoolean()).isTrue();
        assertThat(jdbc.queryForObject("select predicted_expiry_date from inventory_lots where id=?",java.sql.Date.class,id)).isNull();
    }

    // 입고 전 자동 조회·최종 수락·재전송을 기존 일괄 트랜잭션으로 검증함.
    @Test void stockInPreviewAndAtomicAccept() throws Exception {
        int count=jdbc.queryForObject("select count(*) from inventory_lots where user_id=?",Integer.class,USER);
        String preview=json.writeValueAsString(Map.of("ingredientName","닭가슴살","storageLocation","FRIDGE","stockedOn",today().minusDays(1).toString()));
        var response=json.readTree(mvc.perform(post(PREDICT).with(TestJwt.user(USER)).contentType(MediaType.APPLICATION_JSON)
                .content(preview)).andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        assertThat(jdbc.queryForObject("select count(*) from inventory_lots where user_id=?",Integer.class,USER)).isEqualTo(count);
        assertThat(json.readTree(received.get()).get("purpose").asText()).isEqualTo("STOCK_IN");
        String token=response.get("proposalToken").asText();
        var item=new LinkedHashMap<String,Object>(Map.of("ingredientName","닭가슴살","quantity",1,"unit","개",
                "storageLocation","FRIDGE","stockedOn",today().minusDays(1).toString(),"acceptedExpiryProposalToken",token));
        String key=UUID.randomUUID().toString();
        String body=json.writeValueAsString(Map.of("clientRequestId",key,"items",List.of(item)));
        for(int attempt=0;attempt<2;attempt++) mvc.perform(post(LOTS+"/batch").with(TestJwt.user(USER))
                .contentType(MediaType.APPLICATION_JSON).content(body)).andExpect(status().isCreated())
                .andExpect(jsonPath("$.lots[0].expirySource").value("PREDICTED"))
                .andExpect(jsonPath("$.lots[0].predictedExpiryDate").value(today().toString()));
        assertThat(jdbc.queryForObject("select count(*) from inventory_lots where user_id=?",Integer.class,USER)).isEqualTo(count+1);
        assertThat(jdbc.queryForObject("select count(*) from inventory_expiry_events where user_id=?",Integer.class,USER)).isEqualTo(1);
        assertThat(jdbc.queryForObject("select count(*) from inventory_transactions where user_id=?",Integer.class,USER)).isEqualTo(1);
        assertThat(jdbc.queryForObject("select expiry_date from inventory_lots where user_id=?",java.sql.Date.class,USER)).isNull();
        assertThat(jdbc.queryForObject("select is_opened from inventory_lots where user_id=?",Boolean.class,USER)).isNull();
        mvc.perform(post(LOTS+"/batch").with(TestJwt.user(USER)).contentType(MediaType.APPLICATION_JSON)
                .content(json.writeValueAsString(Map.of("clientRequestId",UUID.randomUUID().toString(),"items",List.of(item)))))
                .andExpect(status().isConflict());
        assertThat(jdbc.queryForObject("select count(*) from inventory_lots where user_id=?",Integer.class,USER)).isEqualTo(count+1);
    }

    // 일괄 입고의 기준표 조회는 회원 잠금을 잡는 트랜잭션 밖에서 실행함.
    @Test void batchStockInCallsAiOutsideTransaction() throws Exception {
        String preview=json.writeValueAsString(Map.of("ingredientName","닭가슴살","storageLocation","FRIDGE","stockedOn",today().minusDays(1).toString()));
        var response=json.readTree(mvc.perform(post(PREDICT).with(TestJwt.user(USER)).contentType(MediaType.APPLICATION_JSON)
                .content(preview)).andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        var item=Map.of("ingredientName","닭가슴살","quantity",1,"unit","개","storageLocation","FRIDGE",
                "stockedOn",today().minusDays(1).toString(),"acceptedExpiryProposalToken",response.get("proposalToken").asText());
        var inTransaction=new ArrayList<Boolean>();
        org.mockito.Mockito.doAnswer(call->{
            inTransaction.add(org.springframework.transaction.support.TransactionSynchronizationManager.isActualTransactionActive());
            return call.callRealMethod();
        }).when(predictions).previewStockIn(org.mockito.ArgumentMatchers.anyLong(),org.mockito.ArgumentMatchers.anyString(),
                org.mockito.ArgumentMatchers.any(),org.mockito.ArgumentMatchers.any());
        mvc.perform(post(LOTS+"/batch").with(TestJwt.user(USER)).contentType(MediaType.APPLICATION_JSON)
                .content(json.writeValueAsString(Map.of("clientRequestId",UUID.randomUUID().toString(),"items",List.of(item)))))
                .andExpect(status().isCreated()).andExpect(jsonPath("$.lots[0].expirySource").value("PREDICTED"));
        assertThat(inTransaction).containsExactly(false);
    }

    // 직접 기한과 권장 제안 혼합·조건 변경·서버 장애는 입고 전체를 롤백함.
    @Test void invalidStockInProposalRollsBack() throws Exception {
        String preview=json.writeValueAsString(Map.of("ingredientName","닭가슴살","storageLocation","FRIDGE","stockedOn",today().minusDays(1).toString()));
        var result=json.readTree(mvc.perform(post(PREDICT).with(TestJwt.user(USER)).contentType(MediaType.APPLICATION_JSON)
                .content(preview)).andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
        var item=new LinkedHashMap<String,Object>(Map.of("ingredientName","닭가슴살","quantity",1,"unit","개",
                "storageLocation","FRIDGE","stockedOn",today().minusDays(1).toString(),"acceptedExpiryProposalToken",result.get("proposalToken").asText()));
        item.put("expiryDate",today().plusDays(5).toString());
        mvc.perform(post(LOTS+"/batch").with(TestJwt.user(USER)).contentType(MediaType.APPLICATION_JSON)
                .content(json.writeValueAsString(Map.of("clientRequestId",UUID.randomUUID().toString(),"items",List.of(item)))))
                .andExpect(status().isConflict());
        item.remove("expiryDate"); item.put("stockedOn",today().minusDays(2).toString());
        mvc.perform(post(LOTS+"/batch").with(TestJwt.user(USER)).contentType(MediaType.APPLICATION_JSON)
                .content(json.writeValueAsString(Map.of("clientRequestId",UUID.randomUUID().toString(),"items",List.of(item)))))
                .andExpect(status().isConflict());
        assertThat(jdbc.queryForObject("select count(*) from inventory_lots where user_id=?",Integer.class,USER)).isZero();
        assertThat(jdbc.queryForObject("select count(*) from inventory_transactions where user_id=?",Integer.class,USER)).isZero();
    }

    // 제품 표시·고정 날짜 없음 안내의 출처와 주의사항을 보존하고 수락 서명을 발급하지 않음.
    @Test void guidanceOnlyKeepsEvidenceWithoutToken() throws Exception {
        output.set("""
            {"predictable":false,"source":"RULE_BASED","referenceVersion":"storage-rules-20261202-v2",
             "guidanceType":"PRODUCT_LABEL","reasonCode":"NO_REFERENCE_RULE","message":"제품 표시 기한을 입력해 주세요.",
             "sourceReferences":[{"title":"FoodKeeper v128","publisher":"USDA FSIS",
               "url":"https://www.fsis.usda.gov/shared/data/EN/foodkeeper.json","checkedOn":"2026-12-02"}],
             "conditions":["개봉일을 입고일로 간주하지 않음"],"limitations":["제품 표시 우선"]}
            """);
        mvc.perform(post(PREDICT).with(TestJwt.user(USER)).contentType(MediaType.APPLICATION_JSON)
            .content(json.writeValueAsString(Map.of("ingredientName","우유","storageLocation","FRIDGE","stockedOn",today().toString()))))
            .andExpect(status().isOk()).andExpect(jsonPath("$.predictable").value(false))
            .andExpect(jsonPath("$.guidanceType").value("PRODUCT_LABEL"))
            .andExpect(jsonPath("$.conditions[0]").value("개봉일을 입고일로 간주하지 않음"))
            .andExpect(jsonPath("$.sourceReferences[0].publisher").value("USDA FSIS"))
            .andExpect(jsonPath("$.proposalToken").doesNotExist());
        assertThat(jdbc.queryForObject("select count(*) from inventory_lots where user_id=?",Integer.class,USER)).isZero();
    }

    // 날짜 경계와 무관한 상대 입고일로 테스트 로트를 생성함.
    private long create(String name,LocalDate expiry) throws Exception {
        Map<String,Object> body=new LinkedHashMap<>(Map.of("ingredientName",name,"quantity",1,"unit","개",
            "storageLocation","FRIDGE","stockedOn",today().minusDays(1).toString(),"isOpened",false,"stockInSource","DIRECT"));
        if(expiry!=null) body.put("expiryDate",expiry.toString());
        return json.readTree(mvc.perform(post(LOTS).with(TestJwt.user(USER)).contentType(MediaType.APPLICATION_JSON)
            .content(json.writeValueAsString(body))).andExpect(status().isCreated()).andReturn().getResponse().getContentAsString()).get("id").asLong();
    }

    // 읽기 전용 예측 API의 결과를 파싱함.
    private JsonNode propose(long id) throws Exception {
        return json.readTree(mvc.perform(post(PREDICT).with(TestJwt.user(USER)).contentType(MediaType.APPLICATION_JSON)
            .content(json.writeValueAsString(Map.of("lotId",id,"foodState","RAW_FRESH","storageTemperatureC",4,"continuousStorageConfirmed",true,"storageStartConfirmed",true)))).andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
    }

    // 수락 요청을 기존 PATCH API로 전송함.
    private void accept(long id,String token,int statusCode) throws Exception {
        patchBody(id,Map.of("action","ADJUST","acceptedExpiryProposalToken",token),statusCode);
    }

    // 저장 API의 예상 상태를 확인함.
    private void patchBody(long id,Map<String,Object> body,int statusCode) throws Exception {
        mvc.perform(patch(LOTS+"/"+id).with(TestJwt.user(USER)).contentType(MediaType.APPLICATION_JSON)
            .content(json.writeValueAsString(body))).andExpect(status().is(statusCode));
    }

    // 서버와 같은 한국 기준일을 사용함.
    private LocalDate today() { return LocalDate.now(ZoneId.of("Asia/Seoul")); }
}
