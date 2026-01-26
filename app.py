# app.py
from flask import Flask, request, jsonify
from flask_cors import CORS
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from datetime import datetime
import os

app = Flask(__name__)
CORS(app)

@app.route('/')
def home():
    return jsonify({
        'server': 'wall-crawler',
        'status': 'active',
        'endpoints': ['/crawl', '/health']
    })

@app.route('/health')
def health():
    return jsonify({'status': 'healthy'})

@app.route('/crawl', methods=['POST'])
def crawl():
    try:
        data = request.json
        url = data.get('url', 'https://example.com')
        
        # シンプルなクロール
        headers = {'User-Agent': 'Mozilla/5.0'}
        response = requests.get(url, headers=headers, timeout=10)
        
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # リソース抽出
        resources = {
            'images': [img.get('src') for img in soup.find_all('img', src=True)],
            'css': [link.get('href') for link in soup.find_all('link', rel='stylesheet', href=True)],
            'js': [script.get('src') for script in soup.find_all('script', src=True)],
            'links': [a.get('href') for a in soup.find_all('a', href=True)]
        }
        
        return jsonify({
            'url': url,
            'title': soup.title.string if soup.title else '',
            'resources': resources,
            'success': True
        })
        
    except Exception as e:
        return jsonify({'error': str(e), 'success': False}), 500

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
