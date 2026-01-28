# =========================
# IMPORTS
# =========================
import cv2
import easyocr
from selenium.webdriver.support.ui import Select
from selenium.common.exceptions import StaleElementReferenceException
from selenium.common.exceptions import (
    StaleElementReferenceException,
    NoSuchElementException
)
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select, WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.chrome.options import Options

import time
import os
import re
import base64
import cv2
import requests
import os
import base64
import time
from dotenv import load_dotenv

from selenium.webdriver.support.ui import WebDriverWait
from PIL import Image
from io import BytesIO

# =========================
# CONFIG
# =========================
URL = "https://bhulekh.mahabhumi.gov.in/"
CAPTCHA_IMAGE = "captcha.png"
EXTRACTED_IMAGE = "extracted_image.png"
CROPPED_IMAGE = "cropped.png"
INFER_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
API_KEY = os.getenv("NVIDIA_API_KEY")


TARGET_WIDTH = 2400
TARGET_HEIGHT = 1400


load_dotenv()

CROP_X, CROP_Y, CROP_W, CROP_H =  443,355,788,421


# =========================
# DRIVER SETUP
# =========================
def setup_driver():
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--start-maximized")   # full window
    options.add_argument("--force-device-scale-factor=1")
    options.add_argument("--high-dpi-support=1")

    driver = webdriver.Chrome(options=options)
    wait = WebDriverWait(driver, 10)

    driver.get(URL)
    return driver, wait


# =========================
# OCR HELPERS
# =========================
def image_to_base64(path):
    with Image.open(path) as img:
        buffer = BytesIO()
        img.save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode()


def clean_text(text):
    return re.sub(r"[^A-Za-z0-9]", "", text.replace("×", "x"))


def clean_num(text):
    return re.sub(r"[^0-9.]", "", text)



# Initialize reader once (important for performance)
_reader = easyocr.Reader(['en'], gpu=False)

def easyocr_ocr(image_path: str) -> str:
    """
    Perform OCR using EasyOCR with preprocessing.
    Returns detected text as a single string.
    """

    img = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise FileNotFoundError(f"Image not found: {image_path}")

    # 1. Upscale
    img = cv2.resize(img, None, fx=2.5, fy=2.5, interpolation=cv2.INTER_CUBIC)

    # 2. Denoise
    img = cv2.fastNlMeansDenoising(img, h=30)

    # 3. Contrast stretching (preserves lowercase better)
    img = cv2.normalize(img, None, alpha=0, beta=255, norm_type=cv2.NORM_MINMAX)

    # Optional: save debug image
    cv2.imwrite("debug_easyocr.png", img)

    # OCR
    result = _reader.readtext(
        img,
        detail=0,
        paragraph=False,
        allowlist="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    )

    # Join results into a single string
    return "".join(result)



# =========================
# CAPTCHA HANDLING
# =========================
def read_captcha(driver):
    captcha = driver.find_element(
        By.XPATH, '//*[@id="ContentPlaceHolder1_captchaImage"]'
    )
    captcha.screenshot(CAPTCHA_IMAGE)
   

    return easyocr_ocr(
       CAPTCHA_IMAGE
    )



def clear_alert(driver, wait):
    try:
        wait.until(EC.alert_is_present())
        driver.switch_to.alert.accept()
        return True
    except TimeoutException:
        return False


def safe_click(driver, wait, xpath):
    element = wait.until(EC.presence_of_element_located((By.XPATH, xpath)))
    driver.execute_script("arguments[0].scrollIntoView(true);", element)

    try:
        wait.until(EC.element_to_be_clickable((By.XPATH, xpath))).click()
    except Exception:
        driver.execute_script("arguments[0].click();", element)





def wait_for_image_loaded(driver, xpath, timeout=20):
    WebDriverWait(driver, timeout).until(
        lambda d: d.execute_script(
            """
            const img = document.evaluate(
                arguments[0],
                document,
                null,
                XPathResult.FIRST_ORDERED_NODE_TYPE,
                null
            ).singleNodeValue;

            return img && img.complete && img.naturalWidth > 0;
            """,
            xpath
        )
    )

def solve_captcha(driver, wait, retries=20):
    for i in range(retries):
        text = read_captcha(driver)
        print(f"Attempt {i+1} OCR:", repr(text))

        if not text or len(text) < 4:
            print("❌ Bad OCR, retrying...\n")
            continue

        field = driver.find_element(By.XPATH, '//*[@id="ContentPlaceHolder1_txtcaptcha"]')
        field.clear()
        field.send_keys(text)

        safe_click(driver, wait, '//*[@id="ContentPlaceHolder1_btnmainsubmit"]')

        # 🔑 STEP 1: wait for alert (reject case)
        try:
            wait.until(EC.alert_is_present())
            driver.switch_to.alert.accept()
            print("❌ Captcha rejected")
            time.sleep(0.5)
            continue
        except TimeoutException:
            pass  # no alert → accepted

        # 🔑 STEP 2: wait for processing result image
        try:
            wait_for_image_loaded(
                driver,
                '//*[@id="ContentPlaceHolder1_ImgPC"]',
                timeout=20
            )
        except TimeoutException:
            print("❌ Image did not load after captcha")
            continue

        print("✅ Captcha accepted and page loaded")
        return True

    return False


 
# =========================
# FORM SELECTION
# =========================

def safe_select_by_value(driver, wait, xpath, value, retries=3):
    for _ in range(retries):
        try:
            el = wait.until(EC.presence_of_element_located((By.XPATH, xpath)))
            select = Select(el)

            # wait until options are populated
            wait.until(lambda d: any(
                opt.get_attribute("value") == value
                for opt in select.options
            ))

            select.select_by_value(value)
            return

        except (StaleElementReferenceException, NoSuchElementException):
            pass

    raise RuntimeError(f"Option with value {value} not found")

def safe_send_keys(driver, wait, xpath, text):
    el = wait.until(EC.visibility_of_element_located((By.XPATH, xpath)))
    driver.execute_script("arguments[0].value = '';", el)
    el.send_keys(text)




def wait_and_select_survey(driver, wait, full_survey):
    def dropdown_ready(d):
        try:
            dropdown = d.find_element(
                By.XPATH, '//*[@id="ContentPlaceHolder1_ddlsurveyno"]'
            )
            sel = Select(dropdown)
            return len(sel.options) > 1   # populated
        except:
            return False

    # wait only until server finishes binding
    wait.until(dropdown_ready)

    dropdown = driver.find_element(
        By.XPATH, '//*[@id="ContentPlaceHolder1_ddlsurveyno"]'
    )
    sel = Select(dropdown)

    for opt in sel.options:
        if opt.text.strip() == full_survey:
            sel.select_by_visible_text(opt.text)
            return True

    sel.select_by_index(1)
    return True




def split_survey_number(survey_no):
    """
    Input:  '16/2' → ('16', '16/2')
            '16'   → ('16', '16')
    """
    survey_no = str(survey_no).strip()
    if "/" in survey_no:
        base = survey_no.split("/")[0]
        return base, survey_no
    return survey_no, survey_no

def fill_form_inputs(
    driver,
    wait,
    district_value,
    taluka_value,
    village_value,
    survey_no,          # may be "16" or "16/2"
    mobile_number,
    language_value
):
    # -------------------------------
    # District / Taluka / Village
    # -------------------------------
    dist_value = None
    if district_value.lower() =="chandrapur":
        dist_value = '13'

    Select(driver.find_element(
        By.XPATH, '//*[@id="ContentPlaceHolder1_ddlMainDist"]'
    )).select_by_value(dist_value)
    time.sleep(3)


    tal_value = None
    if taluka_value.lower() =="pombhurna":
        tal_value = '10'

    Select(driver.find_element(
        By.XPATH, '//*[@id="ContentPlaceHolder1_ddlTalForAll"]'
    )).select_by_value(tal_value)
    time.sleep(3)

    vill_value = None
    if village_value.lower() =="dongarhaldi 1":
        vill_value = "271300100164010000"

    elif village_value.lower() =="dongarhaldi2":
        vill_value="271300100164040000"

    elif village_value.lower() =="dongarhaldi 3":
        vill_value="271300100164720000"


    Select(driver.find_element(
        By.XPATH, '//*[@id="ContentPlaceHolder1_ddlVillForAll"]'
    )).select_by_value(vill_value)
    time.sleep(2)

    # -------------------------------
    # Survey number handling
    # -------------------------------
    base_survey, full_survey = split_survey_number(survey_no)

    # Enter ONLY base number (e.g. 16)
    survey_input = driver.find_element(
        By.XPATH, '//*[@id="ContentPlaceHolder1_txtcsno"]'
    )
    survey_input.clear()
    survey_input.send_keys(base_survey)
    time.sleep(1)

    # Search
    driver.find_element(
        By.XPATH, '//*[@id="ContentPlaceHolder1_btnsearchfind"]'
    ).click()
    time.sleep(2)

    # Stop if alert
    try:
        WebDriverWait(driver, 1).until(EC.alert_is_present())
        alert = driver.switch_to.alert
        print(":x: Server rejected search:", alert.text)
        alert.accept()
        return False
    except TimeoutException:
        pass

    # -------------------------------
    # Survey dropdown (dynamic match)
    # -------------------------------
    survey_dropdown_el = WebDriverWait(driver, 10).until(
        EC.presence_of_element_located(
            (By.XPATH, '//*[@id="ContentPlaceHolder1_ddlsurveyno"]')
        )
    )
    survey_select = Select(survey_dropdown_el)

    WebDriverWait(driver, 10).until(
        lambda d: len(survey_select.options) > 1
    )

    matched = False
    for option in survey_select.options:
        option_text = option.text.strip()

        # exact match: "16/2"
        if option_text == full_survey:
            survey_select.select_by_visible_text(option_text)
            matched = True
            break

    if not matched:
        print(f":warning: Survey '{full_survey}' not found, selecting first valid option")
        survey_select.select_by_index(1)

    time.sleep(2)

    # -------------------------------
    # Mobile number
    # -------------------------------
    mobile_input = driver.find_element(
        By.XPATH, '//*[@id="ContentPlaceHolder1_txtmobile1"]'
    )
    mobile_input.clear()
    mobile_input.send_keys(mobile_number)
    time.sleep(1)

    # -------------------------------
    # Language
    # -------------------------------
    Select(driver.find_element(
        By.XPATH, '//*[@id="ContentPlaceHolder1_ddllangforAll"]'
    )).select_by_value(language_value)
    time.sleep(1)

    return True
# =========================
# IMAGE PROCESSING
# =========================


#     return CROPPED_IMAGE
def capture_and_crop(driver, wait):
    # Ensure page is fully load
    # wait.until(lambda d: d.execute_script(
    #     "return document.readyState") == "complete")

    # Fix window size for deterministic coordinates
    driver.set_window_size(1920, 1080)
    time.sleep(1.5)

    # Take full viewport screenshot
    driver.save_screenshot(EXTRACTED_IMAGE)

    img = cv2.imread(EXTRACTED_IMAGE)
    if img is None:
        raise RuntimeError("Failed to read full screenshot")

    h, w, _ = img.shape
    print(f"Screenshot size: {w}x{h}")

    # Safety check
    if CROP_X + CROP_W > w or CROP_Y + CROP_H > h:
        raise ValueError("Crop coordinates exceed image bounds")

    cropped = img[
        CROP_Y:CROP_Y + CROP_H,
        CROP_X:CROP_X + CROP_W
    ]

    cv2.imwrite(CROPPED_IMAGE, cropped)

    print("✅ Full screenshot saved:", EXTRACTED_IMAGE)
    print("✅ Cropped region saved:", CROPPED_IMAGE)
    print("Cropped shape:", cropped.shape)

    return CROPPED_IMAGE

## for data extraction from images:
QUERY = """

You are a strict OCR engine for land record documents.

Task:
Extract information ONLY from the column titled 'Name of the occupant'.

You must identify:
1. Cross names (Starts with '[').
2. Normal names (not scratched,do not start with '[')
3. Total area(a+b) (numeric only).

Output STRICTLY as JSON with these keys:
{
  "cross names": [],
  "normal names": [],
  "area": 0.0
}
"""




SUPPORTED_IMAGES = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}

def encode_image(image_path):
    if not os.path.isfile(image_path):
        raise FileNotFoundError(f"File not found: {image_path}")

    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")

def get_extension(image_path):
    return os.path.splitext(image_path)[1][1:].lower()

def chat_with_image(image_path):
    # normalize path
    image_path = os.path.abspath(os.path.expanduser(image_path))

    ext = get_extension(image_path)
    if ext not in SUPPORTED_IMAGES:
        raise ValueError(f"Unsupported image format: {image_path}")

    print(f"Using image: {image_path}")
    b64 = encode_image(image_path)

    content = [
        {"type": "text", "text": QUERY},
        {
            "type": "image_url",
            "image_url": {
                "url": f"data:{SUPPORTED_IMAGES[ext]};base64,{b64}"
            }
        }
    ]

    payload = {
        "model": "nvidia/nemotron-nano-12b-v2-vl",
        "messages": [
            {
                "role": "system",
                "content": "You are a strict OCR and data extraction engine. Follow the output schema exactly. No explanations."
            },
            {
                "role": "user",
                "content": content
            }
        ], 
        "max_tokens": 1024,
        "temperature": 0.7,
    }

    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }

    response = requests.post(INFER_URL, headers=headers, json=payload)
    response.raise_for_status()

    data = response.json()
    # print(data["choices"][0]["message"]["content"]["Names"])
    content_blocks = data["choices"][0]["message"]["content"]
    # content_blocks = data["choices"][0]["message"]["content"]

    content = data["choices"][0]["message"]["content"]

    # Case 1: content is already a string
    if isinstance(content, str):
        return content

    # Case 2: content is a list of blocks
    final_text = ""
    for block in content:
        if isinstance(block, dict) and block.get("type") == "text":
            final_text += block.get("text", "")

    return final_text

import json
import re

def parse_model_response(text: str):
    result = {
        "normal_names": [],
        "crossed_names": [],
        "total_area": 0.0
    }

    if not text:
        return result

    text = text.strip()

    # ==============================
    # REMOVE CODE FENCES
    # ==============================
    if text.startswith("```"):
        text = text.strip("`").strip()

    # REMOVE OPTIONAL 'json' PREFIX
    if text.lower().startswith("json"):
        text = text[4:].strip()

    # ==============================
    # TRY JSON PARSING
    # ==============================
    try:
        data = json.loads(text)

        for k, v in data.items():
            key = k.lower().strip()

            if "cross" in key:
                result["crossed_names"] = v if isinstance(v, list) else []
            elif "normal" in key:
                result["normal_names"] = v if isinstance(v, list) else []
            elif "area" in key:
                result["total_area"] = float(v)

        return result

    except Exception:
        pass  # fallback to regex

    # ==============================
    # FALLBACK REGEX (safety)
    # ==============================
    t = text.lower()

    cross_match = re.search(r"cross names\s*:\s*\[(.*?)\]", t, re.DOTALL)
    if cross_match:
        result["crossed_names"] = [
            n.strip().strip("'\"")
            for n in cross_match.group(1).split(",")
            if n.strip()
        ]

    normal_match = re.search(r"normal names\s*:\s*\[(.*?)\]", t, re.DOTALL)
    if normal_match:
        result["normal_names"] = [
            n.strip().strip("'\"")
            for n in normal_match.group(1).split(",")
            if n.strip()
        ]

    area_match = re.search(r"area\s*:\s*([0-9.]+)", t)
    if area_match:
        result["total_area"] = float(area_match.group(1))

    return result
    
    


import csv


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return list(reader), reader.fieldnames


def write_csv(path, rows, fieldnames):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

import csv
import os

OUTPUT_CSV = "output_results.csv"
OUTPUT_FIELDS = [
    "Sr.No",
    "khasra No",
    
    "normal_names",
    "crossed_names",
    "total_area"
]

# added 
def get_processed_srnos(OUTPUT_CSV):
    if not os.path.exists(OUTPUT_CSV):
        return set()

    with open(OUTPUT_CSV, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return set(str(row["Sr.No"]) for row in reader)

def get_pending_rows(input_rows, processed_srnos):
    return [
        row for row in input_rows
        if str(row["Sr.No"]) not in processed_srnos
    ]

def append_to_output_csv(row_dict):
    file_exists = os.path.exists(OUTPUT_CSV)

    with open(OUTPUT_CSV, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_FIELDS)
        if not file_exists:
            writer.writeheader()
        writer.writerow(row_dict)


def main(path, progress_cb=None):
    load_dotenv()

    csv_path = path
    rows, fieldnames = read_csv(csv_path)

    round_no = 1

    while True:
        print(f"\n🔁 STARTING ROUND {round_no}")

        # 🔹 Find already processed Sr.No from output CSV
        processed_srnos = get_processed_srnos(OUTPUT_CSV)

        # 🔹 Find pending rows (input - output)
        pending_rows = get_pending_rows(rows, processed_srnos)

        if not pending_rows:
            print("✅ All Sr.No processed successfully")
            break   # 🔴 EXIT LOOP

        total = len(pending_rows)
        processed = 0

        for row in pending_rows:
            srno = str(row["Sr.No"])

            if progress_cb:
                progress_cb(srno, processed, total)

            driver = None
            try:
                print(f"▶ Processing Sr.No = {srno}")
                driver, wait = setup_driver()

                dist = row["Dist.Name"].lower()
                tal  = row["Taluka Name"].lower()
                vill = row["Village Name"].lower()
                kr   = str(row["khasra No"])

                ok = fill_form_inputs(
                    driver, wait,
                    district_value=dist,
                    taluka_value=tal,
                    village_value=vill,
                    survey_no=kr,
                    mobile_number="7428730894",
                    language_value="en_in"
                )
                if not ok:
                    raise RuntimeError("Form failed")

                if not solve_captcha(driver, wait):
                    raise RuntimeError("Captcha failed")

                cropped = capture_and_crop(driver, wait)
                if not cropped:
                    raise RuntimeError("Image capture failed")

                # 🔹 Use VLM-based OCR instead of OCRSpace
                text = chat_with_image(EXTRACTED_IMAGE)
                result = parse_model_response(text)


                # 🔹 APPEND immediately to output CSV
                append_to_output_csv({
                    "Sr.No": srno,
                    "khasra No": kr,
                    "normal_names": "; ".join(result.get("normal_names", [])),
                    "crossed_names": "; ".join(result.get("crossed_names", [])),
                    "total_area": result.get("total_area")
                })

                row["Status"] = 1
                print("✅ Data extracted")

            except Exception as e:
                print(f"❌ Row {srno} failed:", e)
                row["Status"] = 0

            finally:
                processed += 1
                write_csv(csv_path, rows, fieldnames)

                if driver:
                    driver.quit()

        round_no += 1

    return OUTPUT_CSV



def run_bhulekh_pipeline(
    district_value: str,
    taluka_value: str,
    village_value: str,
    survey_no: str
):
    load_dotenv()
    driver, wait = setup_driver()

    try:
        ok = fill_form_inputs(
            driver,
            wait,
            district_value=str(district_value),
            taluka_value=str(taluka_value),
            village_value=str(village_value),
            survey_no=str(survey_no),
            mobile_number="7428730894",
            language_value="en_in"
        )

        if not ok:
            return {"error": "Form filling failed"}

        if not solve_captcha(driver, wait):
            return {"error": "Captcha failed"}

        cropped = capture_and_crop(driver, wait)
        if not cropped:
            return {"error": "Image capture failed"}

        text = chat_with_image(EXTRACTED_IMAGE)
        result = parse_model_response(text)
        return result

    finally:
        driver.quit()


if __name__ == "__main__":
    main()
