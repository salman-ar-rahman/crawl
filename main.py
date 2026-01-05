from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Depends
import os
import httpx
from bs4 import BeautifulSoup
from typing import Set, List
from sqlalchemy.orm import Session
from db import init_db, get_db, CrawledUrl

load_dotenv()

init_db()

app = FastAPI()


@app.get("/")
async def root():
    return {"message": "Hello World"}


@app.get("/hello/{name}")
async def say_hello(name: str):
    return {"message": f"Hello {name}"}


async def process_sitemap(client: httpx.AsyncClient, url: str, visited: Set[str]) -> List[str]:

    if url in visited:
        return []
    visited.add(url)

    final_urls = []
    try:
        response = await client.get(url)
        response.raise_for_status()

        soup = BeautifulSoup(response.content, 'xml')

        sitemaps = soup.find_all('sitemap')
        if sitemaps:
            for sm in sitemaps:
                loc = sm.find('loc')
                if loc and loc.text:
                    child_urls = await process_sitemap(client, loc.text, visited)
                    final_urls.extend(child_urls)
        else:
            urls = soup.find_all('url')
            for u in urls:
                loc = u.find('loc')
                if loc and loc.text:
                    final_urls.append(loc.text)

    except Exception as e:
        print(f"Error processing {url}: {e}")

    return final_urls


@app.post("/crawl-sitemap")
async def crawl_sitemap(sitemap_url: str, db: Session = Depends(get_db)):
    try:
        async with httpx.AsyncClient(follow_redirects=True) as client:
            visited = set()
            urls = await process_sitemap(client, sitemap_url, visited)

            saved_count = 0
            for url in urls:
                existing = db.query(CrawledUrl).filter(CrawledUrl.url == url).first()
                if not existing:
                    db_item = CrawledUrl(url=url, source_sitemap=sitemap_url)
                    db.add(db_item)
                    saved_count += 1
            
            db.commit()

            return {
                "total_found": len(urls),
                "newly_saved": saved_count,
                "urls": urls
            }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/urls")
async def get_urls(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    urls = db.query(CrawledUrl).offset(skip).limit(limit).all()
    return urls
