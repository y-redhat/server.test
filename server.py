# server.py - Render用クロールサーバー
from flask import Flask, request, jsonify
from flask_cors import CORS
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
import time
import json
import traceback
import re
from datetime import datetime
import aiohttp
import asyncio
import os

app = Flask(__name__)
CORS(app)

# サーバー状態
server_stats = {
    'start_time': datetime.now(),
    'total_requests': 0,
    'active': True
}

def update_stats():
    """統計を更新"""
    server_stats['total_requests'] += 1
    server_stats['last_request'] = datetime.now().isoformat()
    server_stats['active'] = True

@app.route('/')
def home():
    """ホームページ"""
    update_stats()
    return jsonify({
        'server': 'wall-crawler-api',
        'version': '2.0.0',
        'status': 'active',
        'endpoints': {
            '/': 'サーバー情報',
            '/api/crawl': '動的クロール (POST)',
            '/api/static': '静的クロール (GET/POST)',
            '/api/status': 'サーバー状態',
            '/api/wake': 'サーバー起動'
        },
        'uptime': str(datetime.now() - server_stats['start_time']),
        'requests': server_stats['total_requests']
    })

@app.route('/api/status')
def status():
    """サーバー状態"""
    return jsonify({
        'active': server_stats['active'],
        'uptime_seconds': (datetime.now() - server_stats['start_time']).total_seconds(),
        'total_requests': server_stats['total_requests']
    })

@app.route('/api/wake')
def wake():
    """サーバー起動用"""
    update_stats()
    return jsonify({
        'message': 'Server awakened',
        'timestamp': datetime.now().isoformat()
    })

def fetch_with_proxy(url, proxy_url=None):
    """プロキシ経由で取得"""
    try:
        if proxy_url:
            target_url = proxy_url + requests.utils.quote(url, safe='')
        else:
            target_url = url
        
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'ja,en-US;q=0.7,en;q=0.3',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1'
        }
        
        response = requests.get(target_url, headers=headers, timeout=30, verify=False)
        return response.text if proxy_url else response
        
    except Exception as e:
        print(f"Fetch error: {e}")
        return None

def extract_resources(html, base_url):
    """HTMLからリソースを抽出"""
    soup = BeautifulSoup(html, 'html.parser')
    
    resources = {
        'css': [],
        'js': [],
        'images': [],
        'videos': [],
        'assets': []
    }
    
    # CSSファイル
    for link in soup.find_all('link', rel='stylesheet'):
        href = link.get('href')
        if href:
            full_url = urljoin(base_url, href)
            resources['css'].append({
                'url': full_url,
                'media': link.get('media', 'all'),
                'type': 'external'
            })
    
    # styleタグ
    for style in soup.find_all('style'):
        if style.string:
            resources['css'].append({
                'url': 'inline',
                'content': style.string[:500] + '...' if len(style.string) > 500 else style.string,
                'type': 'inline'
            })
    
    # JavaScriptファイル
    for script in soup.find_all('script'):
        src = script.get('src')
        if src:
            full_url = urljoin(base_url, src)
            resources['js'].append({
                'url': full_url,
                'type': 'external',
                'async': script.get('async', False),
                'defer': script.get('defer', False)
            })
        elif script.string:
            resources['js'].append({
                'url': 'inline',
                'content': script.string[:500] + '...' if len(script.string) > 500 else script.string,
                'type': 'inline'
            })
    
    # 画像
    for img in soup.find_all('img'):
        src = img.get('src')
        if src:
            full_url = urljoin(base_url, src)
            resources['images'].append({
                'url': full_url,
                'alt': img.get('alt', ''),
                'width': img.get('width'),
                'height': img.get('height')
            })
        
        # srcset
        srcset = img.get('srcset')
        if srcset:
            for src_entry in srcset.split(','):
                src_url = src_entry.strip().split(' ')[0]
                if src_url:
                    full_url = urljoin(base_url, src_url)
                    resources['images'].append({
                        'url': full_url,
                        'alt': img.get('alt', ''),
                        'type': 'srcset'
                    })
    
    # 動画
    for video in soup.find_all('video'):
        src = video.get('src')
        if src:
            full_url = urljoin(base_url, src)
            resources['videos'].append({
                'url': full_url,
                'type': 'video',
                'poster': video.get('poster')
            })
        
        # sourceタグ
        for source in video.find_all('source'):
            src = source.get('src')
            if src:
                full_url = urljoin(base_url, src)
                resources['videos'].append({
                    'url': full_url,
                    'type': source.get('type', 'video/mp4')
                })
    
    # その他のアセット（フォント、アイコンなど）
    for link in soup.find_all('link'):
        rel = link.get('rel', [''])[0]
        href = link.get('href')
        
        if href and rel in ['icon', 'shortcut icon', 'apple-touch-icon', 'preload', 'prefetch', 'manifest']:
            full_url = urljoin(base_url, href)
            resources['assets'].append({
                'url': full_url,
                'type': rel,
                'sizes': link.get('sizes')
            })
    
    return resources

def analyze_html_structure(html):
    """HTML構造を分析"""
    soup = BeautifulSoup(html, 'html.parser')
    
    structure = {
        'doctype': '',
        'html_tags': [],
        'head_elements': [],
        'body_elements': [],
        'meta_tags': []
    }
    
    # DOCTYPE
    if soup.contents and hasattr(soup.contents[0], 'string'):
        if 'DOCTYPE' in str(soup.contents[0]):
            structure['doctype'] = str(soup.contents[0])
    
    # メタタグ
    for meta in soup.find_all('meta'):
        structure['meta_tags'].append({
            'name': meta.get('name', meta.get('property', '')),
            'content': meta.get('content', ''),
            'charset': meta.get('charset')
        })
    
    # 主要タグのカウント
    structure['counts'] = {
        'div': len(soup.find_all('div')),
        'span': len(soup.find_all('span')),
        'p': len(soup.find_all('p')),
        'a': len(soup.find_all('a')),
        'img': len(soup.find_all('img')),
        'script': len(soup.find_all('script')),
        'link': len(soup.find_all('link')),
        'style': len(soup.find_all('style'))
    }
    
    return structure

@app.route('/api/static', methods=['GET', 'POST'])
def static_crawl():
    """静的クロールAPI"""
    update_stats()
    start_time = time.time()
    
    try:
        if request.method == 'POST':
            data = request.json
        else:
            data = request.args
        
        url = data.get('url')
        if not url:
            return jsonify({'error': 'URL required'}), 400
        
        # プロキシ設定
        use_proxy = data.get('proxy', 'true').lower() == 'true'
        proxy_url = 'https://api.allorigins.win/raw?url=' if use_proxy else None
        
        print(f"Static crawl started: {url}")
        
        # HTML取得
        html_content = fetch_with_proxy(url, proxy_url)
        if not html_content:
            return jsonify({'error': 'Failed to fetch URL'}), 500
        
        # リソース抽出
        resources = extract_resources(html_content, url)
        
        # HTML構造分析
        structure = analyze_html_structure(html_content)
        
        # 統計
        total_resources = (
            len(resources['css']) + 
            len(resources['js']) + 
            len(resources['images']) + 
            len(resources['videos']) + 
            len(resources['assets'])
        )
        
        result = {
            'success': True,
            'type': 'static',
            'url': url,
            'html_size': len(html_content),
            'html_preview': html_content[:1000] + '...' if len(html_content) > 1000 else html_content,
            'resources': resources,
            'structure': structure,
            'statistics': {
                'total_resources': total_resources,
                'css_files': len(resources['css']),
                'js_files': len(resources['js']),
                'images': len(resources['images']),
                'videos': len(resources['videos']),
                'other_assets': len(resources['assets'])
            },
            'processing_time': round(time.time() - start_time, 2),
            'timestamp': datetime.now().isoformat()
        }
        
        print(f"Static crawl completed: {total_resources} resources found")
        
        return jsonify(result)
        
    except Exception as e:
        error_msg = str(e)
        print(f"Static crawl error: {error_msg}")
        return jsonify({
            'error': error_msg,
            'traceback': traceback.format_exc() if app.debug else None
        }), 500

@app.route('/api/crawl', methods=['POST'])
def dynamic_crawl():
    """動的クロールAPI"""
    update_stats()
    start_time = time.time()
    
    try:
        data = request.json
        url = data.get('url')
        
        if not url:
            return jsonify({'error': 'URL required'}), 400
        
        # 設定
        javascript = data.get('javascript', True)
        depth = int(data.get('depth', 1))
        
        print(f"Dynamic crawl started: {url}")
        
        # 動的クロールのシミュレーション
        # 実際の動的クロールではSelenium/Playwrightを使いますが、
        # Renderの制限上、静的クロールを拡張したものにします
        
        # HTML取得（プロキシ使用）
        proxy_url = 'https://api.allorigins.win/raw?url='
        html_content = fetch_with_proxy(url, proxy_url)
        
        if not html_content:
            # プロキシなしで再試行
            html_content = fetch_with_proxy(url, None)
            if not html_content:
                return jsonify({'error': 'Failed to fetch URL'}), 500
        
        # リソース抽出（より詳細に）
        resources = extract_resources(html_content, url)
        
        # JavaScriptシミュレーション
        if javascript:
            html_content = simulate_javascript(html_content)
        
        # 構造分析
        structure = analyze_html_structure(html_content)
        
        # リンク抽出（再帰的クロールの基礎）
        soup = BeautifulSoup(html_content, 'html.parser')
        links = []
        for a in soup.find_all('a', href=True):
            href = a.get('href')
            if href and href.startswith(('http://', 'https://')):
                links.append({
                    'url': href,
                    'text': a.get_text(strip=True)[:100],
                    'external': not href.startswith(url)
                })
        
        result = {
            'success': True,
            'type': 'dynamic',
            'url': url,
            'html_size': len(html_content),
            'html_content': html_content if len(html_content) < 10000 else html_content[:10000] + '...',
            'resources': resources,
            'structure': structure,
            'links': links[:50],  # 最初の50リンクのみ
            'javascript_enabled': javascript,
            'depth': depth,
            'processing_time': round(time.time() - start_time, 2),
            'timestamp': datetime.now().isoformat()
        }
        
        print(f"Dynamic crawl completed: {len(links)} links found")
        
        return jsonify(result)
        
    except Exception as e:
        error_msg = str(e)
        print(f"Dynamic crawl error: {error_msg}")
        return jsonify({
            'error': error_msg,
            'traceback': traceback.format_exc() if app.debug else None
        }), 500

def simulate_javascript(html_content):
    """JavaScript実行をシミュレート"""
    soup = BeautifulSoup(html_content, 'html.parser')
    
    # noscriptタグを削除
    for noscript in soup.find_all('noscript'):
        noscript.decompose()
    
    # 非表示要素を削除
    for tag in soup.find_all(style=True):
        style = tag['style'].lower()
        if 'display:none' in style or 'visibility:hidden' in style:
            tag.decompose()
    
    # 一般的なJS挿入パターンを模倣
    if soup.body:
        # ランダムな要素を追加（シミュレーション）
        import random
        if random.random() > 0.5:
            new_div = soup.new_tag('div')
            new_div['class'] = 'js-generated'
            new_div.string = 'JavaScript Generated Content'
            soup.body.insert(0, new_div)
    
    return str(soup)

@app.route('/api/batch', methods=['POST'])
def batch_crawl():
    """バッチクロール"""
    update_stats()
    
    data = request.json
    urls = data.get('urls', [])
    crawl_type = data.get('type', 'static')
    
    if not urls:
        return jsonify({'error': 'URLs required'}), 400
    
    if len(urls) > 10:
        return jsonify({'error': 'Maximum 10 URLs allowed'}), 400
    
    results = []
    for url in urls:
        try:
            if crawl_type == 'dynamic':
                # 動的クロール
                response = dynamic_crawl_single(url)
            else:
                # 静的クロール
                response = static_crawl_single(url)
            
            results.append({
                'url': url,
                'success': True,
                'data': response
            })
        except Exception as e:
            results.append({
                'url': url,
                'success': False,
                'error': str(e)
            })
    
    return jsonify({
        'total': len(urls),
        'successful': len([r for r in results if r['success']]),
        'failed': len([r for r in results if not r['success']]),
        'results': results
    })

def static_crawl_single(url):
    """単一URL静的クロール（内部用）"""
    html_content = fetch_with_proxy(url, 'https://api.allorigins.win/raw?url=')
    if not html_content:
        raise Exception('Failed to fetch URL')
    
    resources = extract_resources(html_content, url)
    
    return {
        'resources': resources,
        'html_size': len(html_content)
    }

def dynamic_crawl_single(url):
    """単一URL動的クロール（内部用）"""
    return static_crawl_single(url)  # 簡易実装

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    
    print(f"""
    ╔══════════════════════════════════════╗
    ║   wall-crawler-server v2.0.0         ║
    ║   Port: {port}                        ║
    ║   Time: {datetime.now()}              ║
    ╚══════════════════════════════════════╝
    """)
    
    app.run(
        host='0.0.0.0',
        port=port,
        debug=False,
        threaded=True
    )
