"""실행 진입점: python app.py (uvicorn, 프로세스 1개)

앱 구성은 mealfit_ai 패키지(create_app)에 있다. 테스트와 기존 호출부를 위해 create_app·generate_meals를 다시 내보낸다.
"""
import logging
import os
import socket

from mealfit_ai import create_app
from mealfit_ai.services.meal_plan_service import generate_meals

__all__ = ['create_app', 'generate_meals', 'get_port', 'create_server_socket', 'configure_logging']


# 환경변수 포트를 검증하고 미설정 시 8000을 반환함
def get_port():
    try:
        port = int(os.getenv('PORT', '8000'))
        if not 1 <= port <= 65535:
            raise ValueError()
        return port
    except ValueError:
        raise ValueError('PORT는 1~65535 사이의 정수로 설정해 주세요.') from None


# 서버 소켓을 직접 연다. Windows에서는 포트 재사용(SO_REUSEADDR)을 켜지 않아,
# 이미 떠 있는 구버전 서버와 같은 포트를 함께 잡아 요청이 섞이는 일을 막는다 (uvicorn 기본 소켓은 재사용을 켬)
def create_server_socket(host, port):
    family = socket.AF_INET6 if ':' in host else socket.AF_INET
    sock = socket.socket(family, socket.SOCK_STREAM)
    try:
        if os.name != 'nt':
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((host, port))
    except OSError:
        sock.close()
        raise
    sock.set_inheritable(True)
    return sock


# uvicorn은 자기 로거만 설정하므로, 따로 두지 않으면 서비스의 INFO(인식·OCR·자세·임베딩 처리 시간)가 남지 않는다
def configure_logging():
    logger = logging.getLogger('mealfit_ai')
    logger.setLevel(logging.INFO)
    logger.propagate = False  # 라이브러리가 루트 로거를 설정해도 두 번 찍히지 않게 함
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(name)s: %(message)s'))
        logger.addHandler(handler)


if __name__ == '__main__':
    import uvicorn

    configure_logging()
    # 로컬은 127.0.0.1, 운영 컨테이너는 HOST=0.0.0.0 (docker-compose.prod.yml)으로 backend가 접근한다
    server_socket = create_server_socket(os.getenv('HOST', '127.0.0.1'), get_port())
    uvicorn.Server(uvicorn.Config(create_app(), log_level='info')).run(sockets=[server_socket])
