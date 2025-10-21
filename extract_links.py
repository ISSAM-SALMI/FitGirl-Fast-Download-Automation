import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import time
import re
import os
import signal
import atexit
import csv

options = uc.ChromeOptions()
options.add_argument("--headless")
options.add_argument("--no-sandbox")
options.add_argument("--disable-dev-shm-usage")
options.add_argument("--disable-gpu")
options.add_argument("--disable-web-security")
options.add_argument("--allow-running-insecure-content")

driver = None

def cleanup_driver():
    global driver
    if driver:
        try:
            driver.service.stop()
        except:
            pass
        try:
            driver.close()
        except:
            pass
        try:
            if hasattr(driver, 'service') and driver.service.process:
                driver.service.process.terminate()
        except:
            pass
        driver = None

# Register cleanup function
atexit.register(cleanup_driver)

try:
    driver = uc.Chrome(options=options)
    driver.get("https://paste.fitgirl-repacks.site/?aa7ee62c43546e4f#HdgTUYUKFGRt2uVMyfx4i2KaZ8eS31oLoUJwzMaZqKJ7")

    # Wait for the page content to load
    wait = WebDriverWait(driver, 15)
    wait.until(EC.presence_of_element_located((By.ID, "plaintext")))
    
    # Wait longer for dynamic content
    time.sleep(5)
    
    found_links = []
    
    # Find the plaintext element first
    plaintext_element = driver.find_element(By.ID, "plaintext")
    
    # Find ALL UL elements within the plaintext element
    ul_elements = plaintext_element.find_elements(By.TAG_NAME, "ul")
    
    for ul_index, ul in enumerate(ul_elements):
        # Find all LI elements within this UL
        li_elements = ul.find_elements(By.TAG_NAME, "li")
        
        for li_index, li in enumerate(li_elements):
            try:
                # Find all links within this LI
                links_in_li = li.find_elements(By.TAG_NAME, "a")
                
                # If no direct <a> tags, check for text content that might be a link
                if not links_in_li:
                    li_text = li.text.strip()
                    if li_text:
                        # Extract URLs from text
                        url_patterns = re.findall(r'https?://[^\s]+|magnet:\?[^\s]+|ftp://[^\s]+', li_text)
                        for url in url_patterns:
                            if url not in found_links:
                                found_links.append(url)
                
                # Process <a> tags
                for link in links_in_li:
                    href = link.get_attribute("href")
                    
                    if href and href not in found_links:
                        found_links.append(href)
                    
            except Exception as e:
                continue

    # Create data directory if it doesn't exist
    data_dir = os.path.join(os.path.dirname(__file__), "data")
    os.makedirs(data_dir, exist_ok=True)
    
    # Save links to CSV file
    csv_file_path = os.path.join(data_dir, "extracted_links.csv")
    with open(csv_file_path, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(['Link'])  # Header
        for link in found_links:
            writer.writerow([link])
    
    print(f"Total links extracted: {len(found_links)}")
    print(f"Links saved to: {csv_file_path}")

except Exception as e:
    print(f"Error occurred: {e}")
finally:
    cleanup_driver()