from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import TimeoutException, NoSuchElementException
import time
import os
import glob
import re
import csv

def setup_driver(download_path=None):
    """Setup Chrome driver with appropriate options"""
    chrome_options = Options()
    
    # Set the specific download path
    download_path = r"C:\Users\abdel\OneDrive\Bureau\fit_girl_fast_download_automation\downloads"
    
    # Create directory if it doesn't exist
    if not os.path.exists(download_path):
        os.makedirs(download_path)
        print(f"Created download directory: {download_path}")
    
    # Set download directory
    prefs = {
        "download.default_directory": download_path,
        "download.prompt_for_download": False,
        "download.directory_upgrade": True,
        "safebrowsing.enabled": True,
        "profile.default_content_settings.popups": 0,
        "download.download_restrictions": 3
    }
    chrome_options.add_experimental_option("prefs", prefs)
    
    # Block popups and avoid new windows
    chrome_options.add_argument("--headless")
    chrome_options.add_argument("--disable-popup-blocking")
    chrome_options.add_argument("--disable-extensions")
    chrome_options.add_argument("--disable-blink-features=AutomationControlled")
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    chrome_options.add_experimental_option('useAutomationExtension', False)
    
    driver = webdriver.Chrome(options=chrome_options)
    driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
    return driver, download_path

def read_links_from_csv(csv_path):
    """
    Read all links from the CSV file in the data directory
    """
    links = []
    try:
        with open(csv_path, 'r', encoding='utf-8') as file:
            csv_reader = csv.reader(file)
            header = next(csv_reader)  # Skip header row
            for row in csv_reader:
                if row and row[0].strip():  # Check if link is not empty
                    links.append(row[0].strip())
        
        print(f"✓ Found {len(links)} links in CSV file")
        return links
    
    except FileNotFoundError:
        print(f"✗ CSV file not found: {csv_path}")
        return []
    except Exception as e:
        print(f"✗ Error reading CSV file: {str(e)}")
        return []

def get_downloaded_files(download_path):
    """Get list of files in download directory"""
    return [f for f in os.listdir(download_path) if os.path.isfile(os.path.join(download_path, f))]

def wait_for_download_complete(download_path, timeout=300, check_interval=2):
    """
    Wait for download to complete by monitoring .crdownload files
    """
    print("Monitoring download progress...")
    start_time = time.time()
    
    while time.time() - start_time < timeout:
        # Check for .crdownload files (Chrome download in progress)
        crdownload_files = glob.glob(os.path.join(download_path, "*.crdownload"))
        partial_files = glob.glob(os.path.join(download_path, "*.part"))
        
        if not crdownload_files and not partial_files:
            print("Download completed!")
            return True
        
        # Show progress
        if crdownload_files:
            print(f"Download in progress... ({len(crdownload_files)} file(s) downloading)")
        
        time.sleep(check_interval)
    
    print("Download timeout reached!")
    return False

def get_file_size(download_path, filename):
    """Get file size in MB"""
    filepath = os.path.join(download_path, filename)
    if os.path.exists(filepath):
        return round(os.path.getsize(filepath) / (1024 * 1024), 2)
    return 0

def get_latest_downloaded_file(download_path, existing_files):
    """Get the most recently downloaded file"""
    current_files = get_downloaded_files(download_path)
    new_files = [f for f in current_files if f not in existing_files]
    
    if new_files:
        # Get the most recent file
        latest_file = max(new_files, key=lambda f: os.path.getctime(os.path.join(download_path, f)))
        return latest_file
    return None

def download_file_simple(url):
    """
    Simple version with download tracking
    """
    driver = None
    try:
        driver, download_path = setup_driver()
        wait = WebDriverWait(driver, 20)
        
        print(f"Download path: {download_path}")
        
        # Get existing files before download
        existing_files = set(get_downloaded_files(download_path))
        print(f"Existing files in directory: {len(existing_files)}")
        
        print(f"Navigating to: {url}")
        driver.get(url)
        
        # Wait longer for initial load
        print("Waiting for page to load...")
        time.sleep(8)
        
        main_window = driver.window_handles[0]
        
        # Find button with multiple attempts
        max_attempts = 5
        download_started = False
        
        for attempt in range(max_attempts):
            print(f"Looking for download button (attempt {attempt + 1}/{max_attempts})...")
            
            try:
                # Try different selectors
                selectors = [
                    "/html/body/div[4]",
                    "//button[contains(text(), 'DOWNLOAD')]",
                    "//button[contains(@class, 'link-button')]",
                    "//button[contains(@class, 'gay-button')]"
                ]
                
                button = None
                for selector in selectors:
                    try:
                        button = driver.find_element(By.XPATH, selector)
                        if button.is_displayed() and button.is_enabled():
                            print(f"Found button with: {selector}")
                            break
                    except:
                        continue
                
                if button:
                    print("Clicking download button...")
                    button.click()
                    time.sleep(5)
                    
                    # Handle popups
                    if len(driver.window_handles) > 1:
                        print(f"Closing popups ({len(driver.window_handles) - 1} windows to close)...")
                        for handle in driver.window_handles:
                            if handle != main_window:
                                driver.switch_to.window(handle)
                                print(f"Closing popup window with title: {driver.title}")
                                driver.close()
                        driver.switch_to.window(main_window)
                        time.sleep(2)
                    else:
                        # If no popups, download might have started
                        print("No popups detected, checking if download started...")
                        download_started = True
                        break
                else:
                    print("Button not found, refreshing page...")
                    driver.refresh()
                    time.sleep(5)
                
            except Exception as e:
                print(f"Attempt {attempt + 1} failed: {e}")
                if attempt < max_attempts - 1:
                    print("Retrying...")
                    time.sleep(3)
                else:
                    raise Exception("Failed to download after all attempts")
        
        if download_started:
            # Wait for download to complete with tracking
            print("Waiting for download to complete...")
            success = wait_for_download_complete(download_path, timeout=300)  # 5 minutes timeout
            
            if success:
                # Get the downloaded file
                downloaded_file = get_latest_downloaded_file(download_path, existing_files)
                if downloaded_file:
                    file_size = get_file_size(download_path, downloaded_file)
                    print(f"✓ Download completed successfully!")
                    print(f"✓ File: {downloaded_file}")
                    print(f"✓ Size: {file_size} MB")
                    print(f"✓ Location: {os.path.join(download_path, downloaded_file)}")
                    return True, downloaded_file
                else:
                    print("✗ Download completed but no new file found")
                    return False, None
            else:
                print("✗ Download timeout reached")
                return False, None
        else:
            print("✗ Download never started")
            return False, None
        
    except Exception as e:
        print(f"Error: {str(e)}")
        # Take screenshot for debugging
        if driver:
            try:
                driver.save_screenshot("error_screenshot.png")
                print("Screenshot saved as error_screenshot.png")
            except:
                pass
        return False, None
    finally:
        if driver:
            driver.quit()

def download_multiple_files(urls):
    """
    Download multiple files from fuckingfast.co with tracking
    """
    download_path = r"C:\Users\abdel\OneDrive\Bureau\fit_girl_fast_download_automation\downloads"
    
    # Create directory if it doesn't exist
    if not os.path.exists(download_path):
        os.makedirs(download_path)
    
    successful_downloads = 0
    downloaded_files = []
    
    for i, url in enumerate(urls, 1):
        print(f"\n{'='*60}")
        print(f"DOWNLOADING FILE {i}/{len(urls)}")
        print(f"{'='*60}")
        
        try:
            success, filename = download_file_simple(url)
            if success:
                successful_downloads += 1
                downloaded_files.append(filename)
                print(f"✓ Successfully downloaded file {i}: {filename}")
            else:
                print(f"✗ Failed to download file {i}")
                
        except Exception as e:
            print(f"✗ Error downloading file {i}: {str(e)}")
        
        # Add delay between downloads
        if i < len(urls):
            delay = 10
            print(f"Waiting {delay} seconds before next download...")
            time.sleep(delay)
    
    # Final summary
    print(f"\n{'='*60}")
    print("DOWNLOAD SUMMARY")
    print(f"{'='*60}")
    print(f"Successful downloads: {successful_downloads}/{len(urls)}")
    if downloaded_files:
        print("Downloaded files:")
        for file in downloaded_files:
            file_path = os.path.join(download_path, file)
            file_size = get_file_size(download_path, file)
            print(f"  ✓ {file} ({file_size} MB)")
    print(f"All files saved in: {download_path}")
    print(f"{'='*60}")
    
    return successful_downloads, downloaded_files

def check_download_directory():
    """Check and display download directory status"""
    download_path = r"C:\Users\abdel\OneDrive\Bureau\fit_girl_fast_download_automation\downloads"
    
    if os.path.exists(download_path):
        files = get_downloaded_files(download_path)
        print(f"Download directory: {download_path}")
        print(f"Files in directory: {len(files)}")
        for file in files:
            file_size = get_file_size(download_path, file)
            print(f"  - {file} ({file_size} MB)")
    else:
        print(f"Download directory does not exist: {download_path}")
        print("It will be created automatically when downloading starts.")
    
    return download_path


if __name__ == "__main__":
    # Path to the CSV file containing all links
    csv_file_path = r"C:\Users\abdel\OneDrive\Bureau\fit_girl_fast_download_automation\data\extracted_links.csv"
    
    try:
        # Check download directory first
        print("Checking download directory...")
        download_path = check_download_directory()
        print()
        
        # Read all links from CSV file
        print("Reading links from CSV file...")
        all_links = read_links_from_csv(csv_file_path)
        
        if not all_links:
            print("❌ No links found in CSV file. Please check the file exists and contains valid links.")
            exit(1)
        
        print(f"📋 Total files to download: {len(all_links)}")
        print("="*60)
        
        # Download all files using the download_multiple_files function
        successful_downloads, downloaded_files = download_multiple_files(all_links)
        
        # Final results
        print(f"\n� FINAL RESULTS:")
        print(f"✅ Successfully downloaded: {successful_downloads}/{len(all_links)} files")
        if downloaded_files:
            total_size = sum(get_file_size(download_path, file) for file in downloaded_files)
            print(f"� Total downloaded size: {total_size:.2f} MB")
        print(f"📂 All files saved in: {download_path}")
        
        if successful_downloads == len(all_links):
            print(f"\n🎉 ALL DOWNLOADS COMPLETED SUCCESSFULLY!")
        elif successful_downloads > 0:
            print(f"\n⚠️  PARTIAL SUCCESS: {len(all_links) - successful_downloads} files failed to download")
        else:
            print(f"\n❌ ALL DOWNLOADS FAILED!")
        
    except Exception as e:
        print(f"Fatal error: {e}")