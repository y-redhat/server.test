# server.py - Render用 動的クローラーサーバー
from flask import Flask, request, jsonify
from flask_cors import CORS
import asyncio
import aiohttp
import base64
import json
import traceback
import time
from datetime import datetime
from urllib.parse import urljoin, urlparse
from playwright.async_api import async_playwright
import os

app = Flask(__name__)
CORS(app)

# Render環境で必要な環境変数設定
os.environ['PLAYWRIGHT_BROWSERS_PATH'] = '0'  # Renderのキャッシュパスを利用
os.environ['PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH'] = ''  # デフォルトを使用

# サーバー統計
server_stats = {
    'start_time': datetime.now(),
    'total_requests': 0
}

@app.route('/')
def home():
    """ホームページ"""
    return jsonify({
        'server': 'dynamic-crawler-api',
        'version': '3.0.0',
        'endpoints': {
            '/': 'この情報',
            '/api/crawl': '動的クロール (POST) - 主要エンドポイント',
            '/health': 'ヘルスチェック'
        },
        'features': [
            'JavaScript実行による完全レンダリング',
            '画像のBase64エンコード取得',
            'CSS/JSリソースの抽出',
            '動画・iframe対応',
            'Render最適化'
        ]
    })

@app.route('/health')
def health():
    """ヘルスチェック"""
    return jsonify({'status': 'healthy', 'timestamp': datetime.now().isoformat()})

async def download_resource(session, url):
    """リソースをダウンロードしてBase64エンコード"""
    try:
        async with session.get(url, timeout=10) as response:
            if response.status == 200:
                content = await response.read()
                # MIMEタイプを推測
                content_type = response.headers.get('content-type', 'application/octet-stream')
                b64_data = base64.b64encode(content).decode('utf-8')
                return {
                    'data': f"data:{content_type};base64,{b64_data}",
                    'size': len(content),
                    'success': True
                }
    except Exception as e:
        pass
    return {'success': False}

async def dynamic_crawl_with_playwright(url):
    """Playwrightを使用した動的クロールの核心処理"""
    results = {
        'url': url,
        'html': '',
        'resources': {
            'images': [],
            'stylesheets': [],
            'scripts': [],
            'videos': []
        },
        'metadata': {},
        'screenshot': None
    }
    
    async with async_playwright() as p:
        # Render環境用の設定でブラウザ起動
        browser = await p.chromium.launch(
            headless=True,
            args=['--no-sandbox', '--disable-setuid-sandbox']
        )
        
        context = await browser.new_context(
            viewport={'width': 1920, 'height': 1080},
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        )
        
        page = await context.new_page()
        
        try:
            print(f"Dynamic crawl started: {url}")
            
            # 1. ページに移動して完全にロードを待つ
            await page.goto(url, wait_until='networkidle')
            await page.wait_for_load_state('networkidle')
            
            # 2. スクロールをシミュレートして遅延読み込みコンテンツを取得
            await page.evaluate('window.scrollTo(0, document.body.scrollHeight)')
            await page.wait_for_timeout(1000)
            await page.evaluate('window.scrollTo(0, 0)')
            await page.wait_for_timeout(500)
            
            # 3. 完全にレンダリングされたHTMLを取得
            results['html'] = await page.content()
            
            # 4. スクリーンショットを取得（オプション）
            screenshot_buffer = await page.screenshot(full_page=True)
            results['screenshot'] = base64.b64encode(screenshot_buffer).decode('utf-8')
            
            # 5. メタデータを収集
            results['metadata'] = {
                'title': await page.title(),
                'viewport': await page.evaluate('() => document.querySelector("meta[name=\"viewport\"]")?.content || ""'),
                'description': await page.evaluate('() => document.querySelector("meta[name=\"description\"]")?.content || ""')
            }
            
            # 6. すべてのリソースを収集
            async with aiohttp.ClientSession() as session:
                # 画像の収集とBase64エンコード
                image_elements = await page.query_selector_all('img[src]')
                image_tasks = []
                for idx, img in enumerate(image_elements[:10]):  # 最初の10画像のみ（パフォーマンス考慮）
                    src = await img.get_attribute('src')
                    if src and not src.startswith('data:'):
                        full_url = urljoin(url, src)
                        image_tasks.append(download_resource(session, full_url))
                
                if image_tasks:
                    image_results = await asyncio.gather(*image_tasks)
                    for res in image_results:
                        if res['success']:
                            results['resources']['images'].append(res)
                
                # CSSの収集
                style_elements = await page.query_selector_all('link[rel="stylesheet"][href]')
                for style in style_elements:
                    href = await style.get_attribute('href')
                    if href:
                        full_url = urljoin(url, href)
                        results['resources']['stylesheets'].append({
                            'url': full_url,
                            'media': await style.get_attribute('media') or 'all'
                        })
                
                # JavaScriptの収集
                script_elements = await page.query_selector_all('script[src]')
                for script in script_elements:
                    src = await script.get_attribute('src')
                    if src:
                        full_url = urljoin(url, src)
                        results['resources']['scripts'].append({
                            'url': full_url,
                            'type': await script.get_attribute('type') or 'text/javascript'
                        })
                
                # 動画の収集
                video_elements = await page.query_selector_all('video source[src], video[src]')
                for video in video_elements:
                    src = await video.get_attribute('src')
                    if src:
                        full_url = urljoin(url, src)
                        results['resources']['videos'].append({
                            'url': full_url,
                            'type': await video.get_attribute('type') or 'video/mp4'
                        })
            
            # 7. iframeコンテンツの処理
            iframe_elements = await page.query_selector_all('iframe[src]')
            if iframe_elements:
                results['iframes'] = []
                for iframe in iframe_elements[:3]:  # 最初の3つのiframeのみ
                    src = await iframe.get_attribute('src')
                    if src:
                        full_url = urljoin(url, src)
                        results['iframes'].append({
                            'url': full_url,
                            'width': await iframe.get_attribute('width'),
                            'height': await iframe.get_attribute('height')
                        })
            
            print(f"Dynamic crawl completed: {len(results['resources']['images'])} images, {len(results['html'])} chars")
            
        except Exception as e:
            print(f"Error during crawl: {str(e)}")
            raise e
        finally:
            await browser.close()
    
    return results

@app.route('/api/crawl', methods=['POST'])
def api_crawl():
    """動的クロールAPIエンドポイント"""
    start_time = time.time()
    server_stats['total_requests'] += 1
    
    try:
        # リクエストデータの取得
        data = request.json or {}
        url = data.get('url')
        
        if not url:
            return jsonify({'error': 'URL is required'}), 400
        
        # URLの検証
        parsed = urlparse(url)
        if not parsed.scheme or not parsed.netloc:
            return jsonify({'error': 'Invalid URL format'}), 400
        
        # 非同期のクロール関数を実行
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        try:
            crawl_results = loop.run_until_complete(dynamic_crawl_with_playwright(url))
        finally:
            loop.close()
        
        # レスポンスの構築
        response_data = {
            'success': True,
            'data': {
                'url': crawl_results['url'],
                'metadata': crawl_results['metadata'],
                'html_preview': crawl_results['html'][:2000] + ('...' if len(crawl_results['html']) > 2000 else ''),
                'html_full': crawl_results['html'] if len(crawl_results['html']) < 50000 else crawl_results['html'][:50000] + '...',
                'resources_summary': {
                    'images': len(crawl_results['resources']['images']),
                    'stylesheets': len(crawl_results['resources']['stylesheets']),
                    'scripts': len(crawl_results['resources']['scripts']),
                    'videos': len(crawl_results['resources']['videos'])
                },
                'resources': crawl_results['resources'],
                'screenshot_available': crawl_results['screenshot'] is not None
            },
            'processing_time': round(time.time() - start_time, 2),
            'timestamp': datetime.now().isoformat()
        }
        
        # Base64スクリーンショットが大きすぎる場合は省略
        if crawl_results['screenshot'] and len(crawl_results['screenshot']) < 500000:
            response_data['data']['screenshot'] = crawl_results['screenshot']
        
        return jsonify(response_data)
        
    except Exception as e:
        error_trace = traceback.format_exc()
        print(f"API Error: {str(e)}\n{error_trace}")
        
        return jsonify({
            'success': False,
            'error': str(e),
            'processing_time': round(time.time() - start_time, 2),
            'timestamp': datetime.now().isoformat()
        }), 500

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    
    print(f"""
    ╔══════════════════════════════════════╗
    ║   動的クローラーAPI (v3.0.0)         ║
    ║   Port: {port}                        ║
    ║   Time: {datetime.now()}              ║
    ╚══════════════════════════════════════╝
    """)
    
    app.run(
        host='0.0.0.0',
        port=port,
        debug=False
    )
