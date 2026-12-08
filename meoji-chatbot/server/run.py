import argparse
from pathlib import Path

from meoji_chat.standalone import create_app


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--https', action='store_true', help='Serve with a local TLS certificate on port 5443.')
    args = parser.parse_args()
    ssl_context = None
    if args.https:
        tls = Path(__file__).resolve().parents[1] / '.local' / 'tls'
        cert, key = tls / 'localhost.pem', tls / 'localhost-key.pem'
        if not cert.is_file() or not key.is_file():
            parser.error('HTTPS requires .local/tls/localhost.pem and localhost-key.pem')
        ssl_context = (str(cert), str(key))
    config = {'CHAT_USE_TEAM_CATALOG': True, 'SESSION_COOKIE_SECURE': args.https}
    if args.https:
        config['SESSION_COOKIE_NAME'] = 'meoji_https_session'
    create_app(config).run(host='127.0.0.1', port=5443 if args.https else 5001,
                           debug=False, ssl_context=ssl_context)
