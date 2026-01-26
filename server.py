# server.py - Renderサーバー用API
from flask import Flask, request, jsonify
from flask_cors import CORS
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
import json

app = Flask(__name__)
CORS(app)

@app.route('/api/crawl', methods=['POST'])
def crawl():
    try:
        data = request.json
        url = data.get('url')
        
        if not url:
            return jsonify({'error': 'URLが必要です'}), 400
        
        # 動的クロールのシミュレーション
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        
        response = requests.get(url, headers=headers, timeout=30)
        response.raise_for_status()
        
        # コンテンツ解析
        soup = BeautifulSoup(response.content, 'html.parser')
        
        # メディア抽出
        media = []
        for img in soup.find_all('img'):
            src = img.get('src')
            if src:
                full_url = urljoin(url, src)
                media.append({
                    'type': 'image',
                    'url': full_url,
                    'alt': img.get('alt', '')
                })
        
        for video in soup.find_all('video'):
            src = video.get('src')
            if src:
                full_url = urljoin(url, src)
                media.append({
                    'type': 'video',
                    'url': full_url,
                    'alt': 'video'
                })
        
        # 統計情報
        stats = {
            'images': len(soup.find_all('img')),
            'videos': len(soup.find_all('video')),
            'links': len(soup.find_all('a')),
            'scripts': len(soup.find_all('script')),
            'stylesheets': len(soup.find_all('link', rel='stylesheet'))
        }
        
        return jsonify({
            'html': str(soup.body) if soup.body else str(soup),
            'media': media,
            'assets': [],
            'stats': stats,
            'url': url
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
