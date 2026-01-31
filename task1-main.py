import base64
import datetime
import os
import time
import requests
import json

from bs4 import BeautifulSoup
from random import randint
from urllib.parse import urlparse, parse_qs, unquote, urlunparse
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.wait import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC


TIMESTAMP = datetime.datetime.now().strftime('%Y-%m-%d-%H-%M-%S')
ASSETS_PATH = './assets/'
LIMIT = 10

USER_AGENT = {
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 '
        '(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36'
    )
}

SEARCH_SELECTORS = {
    'Bing': {
        'url': 'https://www.bing.com/search?q=',
        # 'tag': 'li',
        # 'attrs': {'class': 'b_algo'},
        'chain' : 'li.b_algo h2 a'
    },
    'Yahoo!': {
        'url': 'https://search.yahoo.com/search?p=',
        # 'tag': 'a',
        # 'attrs': {'class': 'ac-algo fz-l ac-21th lh-24'},
        'chain': 'ol.searchCenterMiddle div.compTitle a'
    },
    'Ask': {
        'url': 'https://www.ask.com/web?q=',
        'tag': 'div',
        'attrs': {'class': 'PartialSearchResults-item-title'}
    },
    'DuckDuckGo': {
        'url': 'https://duckduckgo.com/html/?q=',
        'tag': 'div',
        'attrs': {'class': 'web-result'},
        'sub_tag': 'a',
        'sub_attrs': {'class': 'result__a'}
    }
}


class SearchEngine:
    @staticmethod
    def search(engine, query, sleep=True):
        if engine not in SEARCH_SELECTORS:
            raise ValueError(f"Engine '{engine}' not supported.")

        if sleep:
            time.sleep(randint(10, 100))

        selector = SEARCH_SELECTORS[engine]
        url = selector['url'] + '+'.join(query.split())
        print(f'Searching {url}')

        return SearchEngine.scrape_search_result(url, engine)

    @staticmethod
    def search_with_selenium(engine, query):
        if engine not in SEARCH_SELECTORS:
            return []

        options = webdriver.ChromeOptions()
        driver = webdriver.Chrome(options=options)

        url = SEARCH_SELECTORS[engine]["url"] + "+".join(query.split())
        driver.get(url)
        driver.implicitly_wait(5)

        results, seen = [], set()
        wait = WebDriverWait(driver, 10)
        scroll_pause = 2
        page_size = 10

        while len(results) < LIMIT:
            try:
                wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, SEARCH_SELECTORS[engine]["chain"])))
            except:
                break

            last_height = driver.execute_script("return document.body.scrollHeight")
            while True:
                driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(scroll_pause)
                new_height = driver.execute_script("return document.body.scrollHeight")
                if new_height == last_height:
                    break
                last_height = new_height

            tags = driver.find_elements(By.CSS_SELECTOR, SEARCH_SELECTORS[engine]["chain"])
            links = [tag.get_attribute("href") for tag in tags if tag.get_attribute("href")]

            for link in links:
                link = get_actual_link(engine, link)
                if not link or link in seen:
                    continue
                results.append(link)
                seen.add(link)
                if len(results) >= LIMIT:
                    break

            if len(results) < LIMIT:
                if len(results) < LIMIT:
                    if engine == 'Yahoo!':
                        first = len(results) + 1
                        next_url = SEARCH_SELECTORS[engine]["url"] + "+".join(query.split()) + f"&b={first}"
                    elif engine == 'Bing':
                        first = len(results) + 1
                        next_url = SEARCH_SELECTORS[engine]["url"] + "+".join(query.split()) + f"&first={first}"
                    # elif engine == 'DuckDuckGo':
                    #     start = len(results)
                    #     next_url = SEARCH_SELECTORS[engine]["url"] + "+".join(query.split()) + f"&s={start}"
                    # elif engine == 'Ask':
                    #     page = len(results) // 10 + 1
                    #     next_url = SEARCH_SELECTORS[engine]["url"] + "+".join(query.split()) + f"&page={page}"
                    else:
                        break
                    print(next_url)
                    driver.get(next_url)
                    time.sleep(2)
            else:
                break

        driver.quit()
        return results

    @staticmethod
    def search_with_beautifulsoup(engine, soup):
        results = []
        seen = set()

        if engine == 'Ask':
            script_tag = soup.find("script", text=lambda t: t and "window.MESON.initialState" in t)
            if script_tag:
                try:
                    script_content = script_tag.string
                    json_text = script_content.split("window.MESON.initialState = ", 1)[1].split(";", 1)[0]
                    data = json.loads(json_text)

                    raw_results = data.get("search", {}).get("webResults", {}).get("results", [])
                    for r in raw_results:
                        link = r.get("url")
                        if not link:
                            continue
                        parsed = urlparse(link)
                        clean_link = urlunparse((parsed.scheme, parsed.netloc, parsed.path, '', '', ''))
                        if clean_link not in seen:
                            results.append(clean_link)
                            seen.add(clean_link)
                        if len(results) >= LIMIT:
                            break
                    if results:
                        return results
                except Exception:
                    pass

            raw_results = soup.select("div.result div.result-url-section a")
            for a_tag in raw_results:
                link = a_tag.get("href")
                if link:
                    clean_link = link.split("?")[0]
                    if clean_link not in seen:
                        results.append(clean_link)
                        seen.add(clean_link)
                    if len(results) >= LIMIT:
                        break

            return results
        elif engine == 'DuckDuckGo':
            selector = SEARCH_SELECTORS[engine]
            raw_results = soup.find_all(selector['tag'], attrs=selector['attrs'])

            for result in raw_results:
                link_tag = result.find(selector['sub_tag'], attrs=selector['sub_attrs'])
                if link_tag:
                    raw_link = link_tag.get("href")
                    link = get_actual_link(engine, raw_link)
                    if link and link not in seen:
                        results.append(link)
                        seen.add(link)
                    if len(results) == LIMIT:
                        break
            return results

    @staticmethod
    def scrape_search_result(url, engine):
        if engine == 'Bing' or engine == 'Yahoo!':
            return SearchEngine.search_with_selenium(engine, query)
        else:
            response = requests.get(url, headers=USER_AGENT)
            soup = BeautifulSoup(response.text, features='html.parser')

            return SearchEngine.search_with_beautifulsoup(engine, soup)

def maybe_base64_decode(val):
    try:
        val += "=" * (-len(val) % 4)
        return base64.urlsafe_b64decode(val).decode('utf-8')
    except Exception:
        return val

def get_actual_link(engine, link):
    if engine == "DuckDuckGo":
        if "duckduckgo.com/l/?" in link:
            qs = parse_qs(urlparse(link).query)
            # print(qs)
            if "uddg" in qs:
                val = unquote(qs["uddg"][0])
                return val
        return link

    elif engine == "Bing":
        if "bing.com/aclick" in link or "bing.com/ck/a" in link:
            qs = parse_qs(urlparse(link).query)
            for param in ["u", "r"]:
                if param in qs:
                    val = unquote(qs[param][0])
                    if val.startswith("a1"):
                        val = val[2:]
                    decoded = maybe_base64_decode(val)
                    return decoded
        return link
    elif engine == "Ask":
        qs = parse_qs(urlparse(link).query)
        if "r" in qs:
            val = unquote(qs["r"][0])
            return maybe_base64_decode(val)
        return link
    elif engine == "Yahoo!":
        parsed = urlparse(link)

        if "search.yahoo.com" in parsed.netloc:
            return ""

        if "r.search.yahoo.com" in parsed.netloc:
            parts = link.split("/RU=")
            if len(parts) > 1:
                real_url = unquote(parts[1].split("/")[0])

                if "search.yahoo.com" in urlparse(real_url).netloc:
                    return ""
                return real_url
        return link

    return link

def read_queries_set():
    queries_set_path = ASSETS_PATH + '100QueriesSet2.txt'
    queries = []
    with open(queries_set_path, 'r') as file:
        for line in file:
            queries.append(line.strip())
    return queries

def add_query_result(engine, query, result):
    os.makedirs(f"./output/task1/{TIMESTAMP}", exist_ok=True)
    file_path = f"./output/task1/{TIMESTAMP}/{engine}_Results.json"

    if os.path.exists(file_path):
        with open(file_path, "r") as f:
            data = json.load(f)
    else:
        data = {}

    if query in data:
        print(f"< Query {query} already exists, skipping.")
        return

    data[query] = result

    with open(file_path, "w") as f:
        json.dump(data, f, indent=4)

if __name__ == '__main__':
    queries = read_queries_set()
    queries_size = len(queries)

    engines = ['DuckDuckGo', 'Bing', 'Ask', 'Yahoo!']
    # engines = ['Yahoo!']
    for engine in engines:
        results = {}
        for idx, query in enumerate(queries):
            print(f'> Using {engine} to search \"{query}\"...')
            result = SearchEngine.search(engine, query)
            print('< ' + json.dumps(result))
            add_query_result(engine, query, result)
            print(f'< [{idx + 1}/{queries_size}] Written query \"{query}\" for engine {engine}.')
