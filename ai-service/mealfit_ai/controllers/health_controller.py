from fastapi import APIRouter

from mealfit_ai.controllers.json_response import json_response

health_router = APIRouter()


@health_router.get('/health')
def health():
    return json_response({'status': 'ok', 'service': 'mealfit-ai'})
