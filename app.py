# app.py - Render用エントリーポイント
"""
このファイルはRenderが最初に実行するファイルです。
サーバーのメインロジックは server.py にあります。
"""
import os

# server.pyからFlaskアプリをインポート
from server import app

# この部分はローカル実行時のみ実行されます
# Renderでは gunicorn が直接 `app` オブジェクトを実行します
if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
