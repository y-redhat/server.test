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
import logging

# ロギング設定
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)

# Render環境で必要な環境変数設定
os.environ['PLAYWRIGHT_BROWSERS_PATH'] = '/opt/render/.cache/ms-playwright'
os.environ['PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS'] = '1'

# サーバー統計
server_stats = {
    'start_time': datetime.now(),
    'total_requests': 0,
    'active_requests': 0
}

@app.route('/')
def home():
    """ホームページ"""
    return jsonify({
        'server': 'dynamic-crawler-api',
        'version': '3.1.0',
        'status': 'running',
        'python_version': os.sys.version,
        'endpoints': {
            '/': 'この情報',
            '/api/crawl': '動的クロール (POST) - 主要エンドポイント',
            '/health': 'ヘルスチェック',
            '/stats': 'サーバー統計'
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
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'uptime': str(datetime.now() - server_stats['start_time'])
    })

@app.route('/stats')
def stats():
    """サーバー統計"""
    return jsonify({
        **server_stats,
        'timestamp': datetime.now().isoformat()
    })

async def download_resource(session, url):
    """リソースをダウンロードしてBase64エンコード"""
    try:
        timeout = aiohttp.ClientTimeout(total=30)
        async with session.get(url, timeout=timeout) as response:
            if response.status == 200:
                content = await response.read()
                # MIMEタイプを推測
                content_type = response.headers.get('content-type', 'application/octet-stream')
                b64_data = base64.b64encode(content).decode('utf-8')
                return {
                    'data': f"data:{content_type};base64,{b64_data}",
                    'size': len(content),
                    'success': True,
                    'url': url
                }
    except Exception as e:
        logger.warning(f"Failed to download {url}: {str(e)}")
    return {'success': False, 'url': url}

async def dynamic_crawl_with_playwright(url):
    """Playwrightを使用した動的クロールの核心処理"""
    logger.info(f"Starting dynamic crawl: {url}")
    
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
    
    try:
        async with async_playwright() as p:
            # Render環境用の設定でブラウザ起動
            browser = await p.chromium.launch(
                headless=True,
                args=[
                    '--no-sandbox',
                    '--disable-setuid-sandbox',
                    '--disable-dev-shm-usage',
                    '--disable-gpu',
                    '--disable-software-rasterizer',
                    '--disable-background-networking',
                    '--disable-default-apps',
                    '--disable-extensions',
                    '--disable-sync',
                    '--disable-translate',
                    '--metrics-recording-only',
                    '--mute-audio',
                    '--no-first-run',
                    '--single-process'
                ]
            )
            
            context = await browser.new_context(
                viewport={'width': 1920, 'height': 1080},
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                java_script_enabled=True,
                ignore_https_errors=True
            )
            
            page = await context.new_page()
            page.set_default_timeout(30000)
            
            try:
                # 1. ページに移動して完全にロードを待つ
                logger.info(f"Navigating to {url}")
                response = await page.goto(url, wait_until='domcontentloaded', timeout=30000)
                
                if not response or not response.ok:
                    raise Exception(f"Failed to load page: {response.status if response else 'No response'}")
                
                await page.wait_for_load_state('networkidle', timeout=30000)
                
                # 2. スクロールをシミュレート
                await page.evaluate('''
                    async () => {
                        await new Promise(resolve => {
                            let totalHeight = 0;
                            const distance = 100;
                            const timer = setInterval(() => {
                                window.scrollBy(0, distance);
                                totalHeight += distance;
                                if (totalHeight >= document.body.scrollHeight) {
                                    clearInterval(timer);
                                    resolve();
                                }
                            }, 100);
                        });
                    }
                ''')
                
                await page.wait_for_timeout(2000)
                
                # 3. 完全にレンダリングされたHTMLを取得
                results['html'] = await page.content()
                logger.info(f"HTML content length: {len(results['html'])}")
                
                # 4. スクリーンショットを取得（オプション）
                try:
                    screenshot_buffer = await page.screenshot(full_page=False, type='jpeg', quality=70)
                    results['screenshot'] = base64.b64encode(screenshot_buffer).decode('utf-8')
                except Exception as e:
                    logger.warning(f"Screenshot failed: {str(e)}")
                
                # 5. メタデータを収集
                results['metadata'] = {
                    'title': await page.title() or '',
                    'viewport': await page.evaluate('''() => {
                        const meta = document.querySelector('meta[name="viewport"]');
                        return meta ? meta.content : '';
                    }''') or '',
                    'description': await page.evaluate('''() => {
                        const meta = document.querySelector('meta[name="description"]');
                        return meta ? meta.content : '';
                    }''') or '',
                    'url': await page.url(),
                    'status': response.status
                }
                
                # 6. リソース収集（非同期）
                async with aiohttp.ClientSession() as session:
                    tasks = []
                    
                    # 画像収集（最初の5枚のみ）
                    images = await page.query_selector_all('img[src]')
                    for img in images[:5]:
                        src = await img.get_attribute('src')
                        if src and not src.startswith('data:'):
                            full_url = urljoin(url, src)
                            tasks.append(download_resource(session, full_url))
                    
                    # CSS収集
                    styles = await page.query_selector_all('link[rel="stylesheet"][href]')
                    for style in styles[:5]:
                        href = await style.get_attribute('href')
                        if href:
                            full_url = urljoin(url, href)
                            results['resources']['stylesheets'].append({'url': full_url})
                    
                    # JavaScript収集
                    scripts = await page.query_selector_all('script[src]')
                    for script in scripts[:5]:
                        src = await script.get_attribute('src')
                        if src:
                            full_url = urljoin(url, src)
                            results['resources']['scripts'].append({'url': full_url})
                    
                    # リソースダウンロード実行
                    if tasks:
                        download_results = await asyncio.gather(*tasks, return_exceptions=True)
                        for res in download_results:
                            if isinstance(res, dict) and res.get('success'):
                                results['resources']['images'].append(res)
                
                logger.info(f"Crawl completed: {len(results['resources']['images'])} images downloaded")
                
            except Exception as e:
                logger.error(f"Error during page processing: {str(e)}")
                raise
            finally:
                await browser.close()
    
    except Exception as e:
        logger.error(f"Playwright error: {str(e)}")
        raise
    
    return results

def run_async_task(coro):
    """非同期タスクを実行するヘルパー関数"""
    try:
        # Python 3.12以降の実行方法
        return asyncio.run(coro)
    except RuntimeError:
        # 既存のイベントループがある場合
        loop = asyncio.get_event_loop()
        return loop.run_until_complete(coro)

@app.route('/api/crawl', methods=['POST'])
def api_crawl():
    """動的クロールAPIエンドポイント"""
    start_time = time.time()
    server_stats['total_requests'] += 1
    server_stats['active_requests'] += 1
    
    try:
        # リクエストデータの取得
        data = request.get_json(silent=True) or {}
        url = data.get('url')
        
        if not url:
            return jsonify({'error': 'URL is required'}), 400
        
        # URLの検証
        parsed = urlparse(url)
        if not parsed.scheme or not parsed.netloc:
            return jsonify({'error': 'Invalid URL format'}), 400
        
        # スキームを強制
        if not parsed.scheme.startswith('http'):
            url = 'https://' + parsed.netloc + parsed.path
        
        logger.info(f"Crawl request: {url}")
        
        # 非同期クロール実行
        crawl_results = run_async_task(dynamic_crawl_with_playwright(url))
        
        # レスポンスの構築（サイズ制限）
        html_content = crawl_results['html']
        if len(html_content) > 100000:
            html_content = html_content[:100000] + "... [truncated]"
        
        response_data = {
            'success': True,
            'data': {
                'url': crawl_results['url'],
                'metadata': crawl_results['metadata'],
                'html_preview': html_content[:5000] + ('...' if len(html_content) > 5000 else ''),
                'html_full': html_content,
                'resources_summary': {
                    'images': len(crawl_results['resources']['images']),
                    'stylesheets': len(crawl_results['resources']['stylesheets']),
                    'scripts': len(crawl_results['resources']['scripts']),
                    'videos': len(crawl_results['resources']['videos'])
                },
                'resources': crawl_results['resources'],
                'screenshot_available': bool(crawl_results['screenshot'])
            },
            'processing_time': round(time.time() - start_time, 2),
            'timestamp': datetime.now().isoformat()
        }
        
        # スクリーンショットが大きすぎる場合は省略
        if crawl_results['screenshot'] and len(crawl_results['screenshot']) < 200000:
            response_data['data']['screenshot'] = crawl_results['screenshot']
        else:
            response_data['data']['screenshot_available'] = False
        
        logger.info(f"Crawl completed in {response_data['processing_time']}s")
        return jsonify(response_data)
        
    except Exception as e:
        error_trace = traceback.format_exc()
        logger.error(f"API Error: {str(e)}\n{error_trace}")
        
        return jsonify({
            'success': False,
            'error': str(e),
            'error_type': type(e).__name__,
            'processing_time': round(time.time() - start_time, 2),
            'timestamp': datetime.now().isoformat()
        }), 500
    finally:
        server_stats['active_requests'] -= 1

def create_app():
    """アプリケーション作成（Gunicorn用）"""
    return app

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    
    print(f"""
    ╔══════════════════════════════════════╗
    ║   動的クローラーAPI (v3.1.0)         ║
    ║   Port: {port}                        ║
    ║   Python: {os.sys.version.split()[0]}                ║
    ║   Time: {datetime.now()}              ║
    ╚══════════════════════════════════════╝
    """)
    
    # 開発サーバー
    app.run(
        host='0.0.0.0',
        port=port,
        debug=False,
        threaded=True
    )
