from flask import Blueprint, current_app, jsonify, request

expiry_bp = Blueprint('expiry', __name__)


# 재고나 이력을 변경하지 않고 보관 권장 기간만 반환함.
@expiry_bp.post('/ai/expiry/predict')
def predict_expiry():
    predictor = current_app.config.get('EXPIRY_PREDICTOR') or current_app.extensions['expiry_predictor']
    body=request.get_json(silent=True)
    if isinstance(body,dict) and body.get('purpose')=='STOCK_IN':
        return jsonify(predictor.preview_stock_in(body))
    return jsonify(predictor.predict(body))


# 표준59종의 근거 확보와 조건별 지원 여부를 반환함.
@expiry_bp.get('/ai/expiry/coverage')
def expiry_coverage():
    return jsonify(current_app.extensions['expiry_predictor'].coverage())
