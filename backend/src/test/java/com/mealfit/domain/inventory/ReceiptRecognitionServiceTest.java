package com.mealfit.domain.inventory;

import com.mealfit.domain.inventory.service.ReceiptRecognitionService;
import com.mealfit.global.exception.BusinessException;
import java.io.ByteArrayOutputStream;
import java.awt.image.BufferedImage;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.*;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.http.*;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.web.client.RestClient;
import static org.assertj.core.api.Assertions.*;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.*;
import static org.springframework.test.web.client.response.MockRestResponseCreators.*;

class ReceiptRecognitionServiceTest {
    MockRestServiceServer server;
    ReceiptRecognitionService service;
    com.mealfit.domain.recipe.repository.IngredientStandardRepository standards;
    static final String RESPONSE = """
      {"modelVersion":"receipt-test","status":"SUCCESS","purchaseDate":"2026-11-26","items":[
        {"productName":"당근","ingredientName":"당근","quantity":"2","unit":"개","price":"2000",
         "textConfidence":0.9,"parsingStatus":"CHECK_REQUIRED","requiresConfirmation":true,"mappingStatus":"UNMAPPED"}],
       "warnings":[],"elapsedMs":100}
      """;

    // 기존 응답에 선택 중량 후보만 추가해 이전 계약 호환성을 검사함
    String withWeight(String candidate) {
        return RESPONSE.replace("\"quantity\":\"2\",\"unit\":\"개\"", "\"quantity\":null,\"unit\":null")
                .replace("\"price\":", "\"quantityStatus\":\"UNCERTAIN\",\"weightCandidate\":" + candidate + ",\"price\":");
    }

    // 확인용 중량은 전달하지만 실제 입고 수량으로 승격하지 않음
    @Test void optionalWeightRequiresUserConfirmation() throws Exception {
        String candidate = """
            {"quantity":"500","unit":"g","source":"V5_CONTEXT","scope":"PACKAGE_WEIGHT",
             "textConfidence":0.96,"requiresConfirmation":true}
            """;
        server.expect(anything()).andRespond(withSuccess(withWeight(candidate), MediaType.APPLICATION_JSON));
        var item = service.recognize(image()).items().getFirst();
        assertThat(item.quantity()).isNull();
        assertThat(item.unit()).isNull();
        assertThat(item.weightCandidate().quantity()).isEqualTo("500");
        assertThat(item.weightCandidate().requiresConfirmation()).isTrue();
    }

    // 보조 OCR이 깨진 규격을 다시 읽어 채운 수량은 출처와 함께 그대로 전달함
    @Test void rereadQuantityKeepsItsSource() throws Exception {
        String json = RESPONSE.replace("\"price\":", "\"quantityStatus\":\"PROPOSED\",\"quantitySource\":\"V5_REREAD\",\"price\":");
        server.expect(anything()).andRespond(withSuccess(json, MediaType.APPLICATION_JSON));
        var item = service.recognize(image()).items().getFirst();
        assertThat(item.quantity()).isEqualByComparingTo("2");
        assertThat(item.quantitySource()).isEqualTo("V5_REREAD");
    }

    // 알 수 없는 출처나 수량 없는 재인식 표시는 응답 계약 위반으로 막음
    @ParameterizedTest @ValueSource(strings = {
        "\"quantityStatus\":\"PROPOSED\",\"quantitySource\":\"GUESS\",",
        "\"quantityStatus\":\"UNCERTAIN\",\"quantitySource\":\"V5_REREAD\","})
    void invalidQuantitySourceIsRejected(String fields) throws Exception {
        server.expect(anything()).andRespond(withSuccess(RESPONSE.replace("\"price\":", fields + "\"price\":"), MediaType.APPLICATION_JSON));
        var file = image();
        assertThatThrownBy(() -> service.recognize(file)).isInstanceOf(BusinessException.class);
    }

    // 손상된 보조 응답만 제외하고 정상 v3 품목은 유지함
    @ParameterizedTest @ValueSource(strings = {"{}", "\"bad\"", "[]",
        "{\"quantity\":\"5009\",\"unit\":\"g\",\"source\":\"V5_CONTEXT\",\"scope\":\"PACKAGE_WEIGHT\",\"textConfidence\":0.99,\"requiresConfirmation\":true}",
        "{\"quantity\":\"500\",\"unit\":\"g\",\"source\":\"V5_CONTEXT\",\"scope\":\"PACKAGE_WEIGHT\",\"textConfidence\":0.99,\"requiresConfirmation\":false}"})
    void malformedOptionalWeightPreservesItem(String candidate) throws Exception {
        server.expect(anything()).andRespond(withSuccess(withWeight(candidate), MediaType.APPLICATION_JSON));
        var item = service.recognize(image()).items().getFirst();
        assertThat(item.ingredientName()).isEqualTo("당근");
        assertThat(item.weightCandidate()).isNull();
        assertThat(item.quantity()).isNull();
    }

    // 반복 글자 상품명은 확인 후보만 제시하고 사전 표준명으로 확정하지 않음
    @Test void tofuReviewCandidateNeverAutoMatches() throws Exception {
        org.mockito.Mockito.when(standards.findAllByOrderByIdAsc()).thenReturn(java.util.List.of(standard("두부")));
        var response = RESPONSE.replace("\"productName\":\"당근\"", "\"productName\":\"맛있는콩두부부\"")
                .replace("\"ingredientName\":\"당근\"", "\"ingredientName\":\"\"");
        server.expect(anything()).andRespond(withSuccess(response, MediaType.APPLICATION_JSON));
        var item = service.recognize(image()).items().getFirst();
        assertThat(item.ingredientName()).isEmpty();
        assertThat(item.ingredientCandidateName()).isEqualTo("두부");
        assertThat(item.standardMatchStatus()).isEqualTo("UNMAPPED");
    }

    // 표준표의 다른 돼지고기 부위를 삼겹살에 대입하지 않음
    @Test void porkBellyDoesNotBecomeTenderloin() throws Exception {
        org.mockito.Mockito.when(standards.findAllByOrderByIdAsc()).thenReturn(java.util.List.of(standard("돼지 안심")));
        server.expect(anything()).andRespond(withSuccess(RESPONSE.replace("당근", "삼겹살"), MediaType.APPLICATION_JSON));
        var item = service.recognize(image()).items().getFirst();
        assertThat(item.ingredientName()).isEmpty();
        assertThat(item.ingredientCandidateName()).isEqualTo("삼겹살");
    }

    // Flask 통신만 대체하고 실제 이미지 검증 코드를 사용함
    @BeforeEach void setup() {
        var builder = RestClient.builder().baseUrl("http://receipt.test");
        server = MockRestServiceServer.bindTo(builder).build();
        standards = org.mockito.Mockito.mock(com.mealfit.domain.recipe.repository.IngredientStandardRepository.class);
        org.mockito.Mockito.when(standards.findAllByOrderByIdAsc()).thenReturn(java.util.List.of(standard("당근")));
        service = new ReceiptRecognitionService(builder.build(), standards);
    }

    // Flask가 제안한 우유는 실제 표준표에 있을 때만 연결하고 수량은 비워 둠
    @ParameterizedTest @ValueSource(strings = {"서울우유", "서울우유1"})
    void brandedMilkUsesExistingStandardWithoutGuessingQuantity(String product) throws Exception {
        org.mockito.Mockito.when(standards.findAllByOrderByIdAsc()).thenReturn(java.util.List.of(standard("우유")));
        String json = RESPONSE.replace("\"productName\":\"당근\"", "\"productName\":\"" + product + "\"")
                .replace("\"ingredientName\":\"당근\"", "\"ingredientName\":\"우유\"")
                .replace("\"quantity\":\"2\",\"unit\":\"개\"", "\"quantity\":null,\"unit\":null")
                .replace("\"price\":", "\"quantityStatus\":\"UNCERTAIN\",\"price\":");
        server.expect(anything()).andRespond(withSuccess(json, MediaType.APPLICATION_JSON));
        var item = service.recognize(image()).items().getFirst();
        assertThat(item.productName()).isEqualTo(product);
        assertThat(item.ingredientName()).isEqualTo("우유");
        assertThat(item.standardMatchStatus()).isEqualTo("MATCHED");
        assertThat(item.quantity()).isNull();
        assertThat(item.unit()).isNull();
        assertThat(item.quantityStatus()).isEqualTo("UNCERTAIN");
    }

    // 일반 우유 표준명만 있을 때 맛 우유·과자를 우유로 후퇴시키지 않음
    @ParameterizedTest @ValueSource(strings = {"딸기우유", "초코우유", "우유맛과자"})
    void flavoredMilkAndSnacksDoNotFallbackToPlainMilk(String product) throws Exception {
        org.mockito.Mockito.when(standards.findAllByOrderByIdAsc()).thenReturn(java.util.List.of(standard("우유")));
        String candidate = product.equals("우유맛과자") ? "" : product;
        String json = RESPONSE.replace("\"productName\":\"당근\"", "\"productName\":\"" + product + "\"")
                .replace("\"ingredientName\":\"당근\"", "\"ingredientName\":\"" + candidate + "\"");
        server.expect(anything()).andRespond(withSuccess(json, MediaType.APPLICATION_JSON));
        var item = service.recognize(image()).items().getFirst();
        assertThat(item.ingredientName()).isEmpty();
        assertThat(item.standardMatchStatus()).isEqualTo("UNMAPPED");
    }

    // 표준 우유가 없으면 후보명만 유지하며 표준명이나 ID를 만들어 내지 않음
    @Test void missingMilkStandardRemainsUnmapped() throws Exception {
        server.expect(anything()).andRespond(withSuccess(RESPONSE.replace("당근", "우유"), MediaType.APPLICATION_JSON));
        var item = service.recognize(image()).items().getFirst();
        assertThat(item.ingredientName()).isEmpty();
        assertThat(item.ingredientCandidateName()).isEqualTo("우유");
        assertThat(item.standardMatchStatus()).isEqualTo("UNMAPPED");
    }

    // 기존 감자·두부 표준명과 방울토마토 별칭 연결을 유지함
    @ParameterizedTest @ValueSource(strings = {"감자", "두부", "방울토마토"})
    void existingVegetableAndTofuStandardsRemainMatched(String candidate) throws Exception {
        org.mockito.Mockito.when(standards.findAllByOrderByIdAsc()).thenReturn(java.util.List.of(
                standard("우유"), standard("감자"), standard("두부"), standard("토마토", "방울토마토")));
        server.expect(anything()).andRespond(withSuccess(RESPONSE.replace("당근", candidate), MediaType.APPLICATION_JSON));
        var item = service.recognize(image()).items().getFirst();
        assertThat(item.ingredientName()).isEqualTo(candidate.equals("방울토마토") ? "토마토" : candidate);
        assertThat(item.standardMatchStatus()).isEqualTo("MATCHED");
    }

    // 개인정보가 없는 가상 이미지를 메모리에 만듦
    MockMultipartFile image() throws Exception {
        var bytes = new ByteArrayOutputStream();
        ImageIO.write(new BufferedImage(20, 30, BufferedImage.TYPE_INT_RGB), "png", bytes);
        return new MockMultipartFile("image", "private-name.png", "image/png", bytes.toByteArray());
    }

    // 분석 요청에는 사용자 식별 정보와 원본 파일명이 포함되지 않음
    @Test void forwardsOnlyImage() throws Exception {
        server.expect(requestTo("http://receipt.test/ai/ocr/receipt")).andExpect(method(HttpMethod.POST))
            .andExpect(headerDoesNotExist("Authorization")).andExpect(headerDoesNotExist("X-User-Id"))
            .andExpect(request -> assertThat(((org.springframework.mock.http.client.MockClientHttpRequest)request).getBodyAsString())
                .doesNotContain("private-name", "userId").contains("receipt.png"))
            .andRespond(withSuccess(RESPONSE, MediaType.APPLICATION_JSON));
        assertThat(service.recognize(image()).items().getFirst().ingredientName()).isEqualTo("당근");
        server.verify();
    }

    // OCR 미준비·시간 초과·서버 오류를 정상 결과로 위장하지 않음
    @ParameterizedTest @ValueSource(ints = {400, 404, 413, 503, 504, 500})
    void upstreamFailure(int status) throws Exception {
        server.expect(anything()).andRespond(withStatus(HttpStatusCode.valueOf(status)));
        var file = image();
        assertThatThrownBy(() -> service.recognize(file)).isInstanceOf(BusinessException.class);
    }

    // 연결 실패와 읽기 시간 초과를 별도로 안전하게 처리함
    @Test void timeout() throws Exception {
        server.expect(anything()).andRespond(withException(new java.net.SocketTimeoutException()));
        var file = image();
        assertThatThrownBy(() -> service.recognize(file)).isInstanceOf(BusinessException.class);
    }

    // 잘못된 JSON 계약과 자동 확정 결과를 차단함
    @Test void malformedResponse() throws Exception {
        server.expect(anything()).andRespond(withSuccess(RESPONSE.replace("CHECK_REQUIRED", "CONFIRMED"), MediaType.APPLICATION_JSON));
        var file = image();
        assertThatThrownBy(() -> service.recognize(file)).isInstanceOf(BusinessException.class);
    }

    // 손상되거나 과도하게 큰 파일은 AI 호출 전에 차단함
    @Test void invalidImage() {
        for (byte[] bytes : new byte[][] {new byte[] {1, 2}, new byte[10*1024*1024+1]}) {
            var file = new MockMultipartFile("image", "x.png", "image/png", bytes);
            assertThatThrownBy(() -> service.recognize(file)).isInstanceOf(BusinessException.class);
        }
        server.verify();
    }
    // 내부 영수증 경로가 없는 서버는 OCR 서비스 미준비로 구분함
    @Test void missingRouteIsUnavailable() throws Exception {
        server.expect(anything()).andRespond(withStatus(HttpStatus.NOT_FOUND));
        var file = image();
        assertThatThrownBy(() -> service.recognize(file)).isInstanceOfSatisfying(BusinessException.class,
                error -> assertThat(error.getErrorCode()).isEqualTo(com.mealfit.global.exception.ErrorCode.INVENTORY_RECEIPT_UNAVAILABLE));
    }

    // OCR 성공 후 품목 미발견은 잘못된 응답으로 거부하지 않음
    @ParameterizedTest @ValueSource(strings = {"NO_ITEMS", "NO_TEXT"})
    void legitimateEmptyResult(String status) throws Exception {
        String body = "{\"modelVersion\":\"receipt-test\",\"status\":\"" + status
                + "\",\"items\":[],\"warnings\":[],\"elapsedMs\":100}";
        server.expect(anything()).andRespond(withSuccess(body, MediaType.APPLICATION_JSON));
        assertThat(service.recognize(image()).status()).isEqualTo(status);
    }

    // 미확인 상품명은 분석 후보로만 전달하며 입고 검증은 기존 필수 이름 규칙을 유지함
    @Test void unmappedNameCanBeReviewed() throws Exception {
        server.expect(anything()).andRespond(withSuccess(RESPONSE.replace("\"ingredientName\":\"당근\"", "\"ingredientName\":\"\"").replace("\"productName\":\"당근\"", "\"productName\":\"알수없는상품\""), MediaType.APPLICATION_JSON));
        assertThat(service.recognize(image()).items().getFirst().ingredientName()).isEmpty();
    }

    // DB 쓰기 없이 표준명과 별칭 조회 결과를 구성함
    private com.mealfit.domain.recipe.entity.IngredientStandard standard(String name, String... aliases) {
        var value = org.springframework.beans.BeanUtils.instantiateClass(com.mealfit.domain.recipe.entity.IngredientStandard.class);
        org.springframework.test.util.ReflectionTestUtils.setField(value, "name", name);
        org.springframework.test.util.ReflectionTestUtils.setField(value, "aliases", new java.util.HashSet<>(java.util.List.of(aliases)));
        return value;
    }

    // 기존 표준표의 별칭만으로 표준명을 확정하며 존재하지 않는 라면 ID는 만들지 않음
    @Test void matchesStandardAndAliasesButNotSubstring() throws Exception {
        org.mockito.Mockito.when(standards.findAllByOrderByIdAsc()).thenReturn(java.util.List.of(standard("감자"), standard("양파"), standard("치즈"), standard("참치 통조림", "참치캔")));
        for (String[] sample : new String[][] {{"감자","감자","감자","MATCHED"},{"국산양파","양파","양파","MATCHED"},
                {"신라면","라면","","UNMAPPED"},{"치즈 라면","라면","","UNMAPPED"},{"참치캔","","참치 통조림","MATCHED"}}) {
            String json = RESPONSE.replace("\"productName\":\"당근\"", "\"productName\":\""+sample[0]+"\"")
                .replace("\"ingredientName\":\"당근\"", "\"ingredientName\":\""+sample[1]+"\"");
            server.expect(anything()).andRespond(withSuccess(json, MediaType.APPLICATION_JSON));
            var item = service.recognize(image()).items().getFirst();
            assertThat(item.ingredientName()).isEqualTo(sample[2]);
            assertThat(item.standardMatchStatus()).isEqualTo(sample[3]);
            server.verify();
            server.reset();
        }
    }

    // 같은 별칭이 서로 다른 표준명을 가리키면 자동 확정하지 않음
    @Test void ambiguousAliasRemainsEditable() throws Exception {
        org.mockito.Mockito.when(standards.findAllByOrderByIdAsc()).thenReturn(java.util.List.of(standard("감자", "당근"), standard("양파", "당근")));
        server.expect(anything()).andRespond(withSuccess(RESPONSE, MediaType.APPLICATION_JSON));
        var item = service.recognize(image()).items().getFirst();
        assertThat(item.ingredientName()).isEmpty();
        assertThat(item.ingredientCandidateName()).isEqualTo("당근");
        assertThat(item.standardMatchStatus()).isEqualTo("AMBIGUOUS");
    }

    // 문자 신뢰도가 낮으면 이름이 일치해도 표준명 자동 입력을 보류함
    @Test void lowConfidenceDoesNotBecomeAnAutomaticStandard() throws Exception {
        server.expect(anything()).andRespond(withSuccess(RESPONSE.replace("0.9", "0.4"), MediaType.APPLICATION_JSON));
        var item = service.recognize(image()).items().getFirst();
        assertThat(item.standardMatchStatus()).isEqualTo("UNMAPPED");
        assertThat(item.ingredientName()).isEmpty();
    }

    // 단위 미확인 결과는 사용자 수정 전까지 수량을 채우지 않고 그대로 전달함
    @Test void uncertainInventoryUnitRemainsNull() throws Exception {
        String json=RESPONSE.replace("\"quantity\":\"2\"", "\"quantity\":null")
                .replace("\"unit\":\"개\"", "\"unit\":null")
                .replace("\"price\":\"2000\"", "\"purchaseQuantity\":\"2\",\"purchaseUnit\":null,\"quantityStatus\":\"UNCERTAIN\",\"price\":\"2000\"");
        server.expect(anything()).andRespond(withSuccess(json, MediaType.APPLICATION_JSON));
        var item=service.recognize(image()).items().getFirst();
        assertThat(item.quantity()).isNull();
        assertThat(item.unit()).isNull();
        assertThat(item.purchaseQuantity()).isEqualByComparingTo("2");
        assertThat(item.purchaseUnit()).isNull();
        assertThat(item.quantityStatus()).isEqualTo("UNCERTAIN");
        assertThat(item.ingredientName()).isEqualTo("당근");
    }

}
