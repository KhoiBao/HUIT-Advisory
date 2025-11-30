import logging
import requests
import xml.etree.ElementTree as ET
from services.knowledge_service import insert_from_url
from qdrant_client import QdrantClient
import xml.dom.minidom
from bs4 import BeautifulSoup

def crawl_product_sitemap(product_sitemap_url: str, qdrant_client: QdrantClient, collection_name: str):
    try:
        response = requests.get(product_sitemap_url)
        response.raise_for_status()
        xml_str = response.text
        root = xml.dom.minidom.parseString(xml_str)
        urls = [url.firstChild.nodeValue for url in root.getElementsByTagName('loc')]
        print("product url", urls)
        
        for product_url in urls:
            crawl_product_insert(product_url, qdrant_client, collection_name)
                
    except requests.RequestException as e:
        print(f"Lỗi khi lấy dữ liệu từ sitemap sản phẩm: {e}")

def crawl_sitemap_and_insert(sitemap_url: str, qdrant_client: QdrantClient, collection_name: str):
    try:
        # Lấy dữ liệu từ sitemap.xml
        response = requests.get(sitemap_url)
        response.raise_for_status()
        
        xml_str = response.text
        root = xml.dom.minidom.parseString(xml_str)
        urls = [url.firstChild.nodeValue for url in root.getElementsByTagName('loc')]
        print("urls", urls)
        # Chèn từng URL vào Qdrant
        for url in urls:
            crawl_product_sitemap(url, qdrant_client, collection_name)
                
    except requests.RequestException as e:
        print(f"Lỗi khi lấy dữ liệu từ sitemap: {e}")

def crawl_product_insert(products_url: str, qdrant_client: QdrantClient, collection_name: str):
    try:
        response = requests.get(products_url)
        response.raise_for_status()
    except requests.RequestException as e:
        logging.error(f"crawl_product_insert => Lỗi khi lấy dữ liệu từ URL {products_url}: {e}")
        return False

    # Xử lý HTML với BeautifulSoup
    soup = BeautifulSoup(response.text, 'html.parser')
    # Lấy khối theo query_selector
    selected_block = soup.select_one('.product-list__item > .product-item')
    print("selected_block:", selected_block, products_url)
    if selected_block == None:
        success = insert_from_url(products_url, qdrant_client, collection_name, 'wrapperPdPage', '')
        print("insert selected_block none", products_url, success)
    else:
        elements_a = selected_block.find_all('a')
        for a in elements_a:
            success = insert_from_url(a.get_text(strip=True), qdrant_client, collection_name, 'wrapperPdPage', '')
            print("insert selected_block !none", a.get_text(strip=True), success)
