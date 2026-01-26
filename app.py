#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
wall-crawler アプリケーション エントリーポイント
Renderデプロイ用: サーバーが自動的に実行するメインファイル
"""

import os
import sys
import traceback

# 必要なライブラリのインポートエラーをキャッチ
try:
    from flask import Flask, request, jsonify
    from flask_cors import CORS
    print("✓ Flask および flask-cors のインポートに成功しました")
except ImportError as e:
    print(f"✗ モジュールのインポートに失敗しました: {e}")
    print("requirements.txt を確認してください")
    sys.exit(1)

def create_app():
    """
    Flaskアプリケーションを作成する
    """
    # Flaskアプリのインスタンスを作成
    app_instance = Flask(__name__)
    
    # CORSを有効化（すべてのオリジンからアクセスを許可）
    CORS(app_instance)
    
    # 基本設定
    app_instance.config['JSON_AS_ASCII'] = False  # 日本語文字化け防止
    app_instance.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB制限
    
    # サーバー統計情報
    server_stats = {
        'start_time': None,
        'request_count': 0,
        'status': 'active'
    }
    
    @app_instance.route('/')
    def home():
        """ルートエンドポイント: サーバー情報を返す"""
        return jsonify({
            'service': 'wall-crawler-api',
            'version': '2.0.0',
            'status': 'running',
            'endpoints': ['/', '/health', '/api/static', '/api/crawl']
        })
    
    @app_instance.route('/health')
    def health_check():
        """ヘルスチェックエンドポイント"""
        return jsonify({
            'status': 'healthy',
            'timestamp': '2025-01-01T00:00:00Z',  # 実際にはdatetime.now()を使用
            'service': 'wall-crawler'
        })
    
    @app_instance.route('/api/static', methods=['GET', 'POST'])
    def static_crawl_api():
        """静的クロールAPI - 簡易版"""
        try:
            # リクエストデータの取得
            if request.method == 'POST':
                data = request.get_json()
                url = data.get('url', 'https://example.com')
            else:
                url = request.args.get('url', 'https://example.com')
            
            # 簡易的なレスポンス
            return jsonify({
                'success': True,
                'type': 'static',
                'url': url,
                'message': '静的クロールAPIは動作しています',
                'note': '完全な機能は server.py に実装されています'
            })
            
        except Exception as e:
            return jsonify({
                'success': False,
                'error': str(e),
                'type': 'static'
            }), 500
    
    @app_instance.route('/api/crawl', methods=['POST'])
    def dynamic_crawl_api():
        """動的クロールAPI - 簡易版"""
        try:
            data = request.get_json()
            url = data.get('url', 'https://example.com')
            
            return jsonify({
                'success': True,
                'type': 'dynamic',
                'url': url,
                'message': '動的クロールAPIは動作しています',
                'note': '完全な機能は server.py に実装されています'
            })
            
        except Exception as e:
            return jsonify({
                'success': False,
                'error': str(e),
                'type': 'dynamic'
            }), 500
    
    # カスタムエラーハンドラー
    @app_instance.errorhandler(404)
    def not_found(error):
        return jsonify({'error': 'エンドポイントが見つかりません'}), 404
    
    @app_instance.errorhandler(500)
    def internal_error(error):
        return jsonify({'error': '内部サーバーエラー'}), 500
    
    print("✓ Flaskアプリケーションの作成が完了しました")
    return app_instance

# グローバルなappインスタンスを作成
app = create_app()

# 開発用: ローカル実行時のみこのコードが実行される
if __name__ == '__main__':
    print("wall-crawler サーバーを起動しています...")
    port = int(os.environ.get('PORT', 5000))
    app.run(
        host='0.0.0.0',
        port=port,
        debug=False,  # 本番環境では必ずFalseに
        threaded=True
    )
