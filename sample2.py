import streamlit as st
import pdfplumber
import pandas as pd
import io
import re
import numpy as np
import requests
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from io import BytesIO
import cv2
import numpy as np
from PIL import Image
import pytesseract
import json
from typing import Dict, List, Optional, Tuple
import time

# --- Helper function for PDF extraction ---
def format_indian_currency(number):
    """
    Formats a number into Indian currency style (₹ ##,##,##,###).
    
    Args:
        number (float or int): The number to format.
        
    Returns:
        str: The formatted currency string.
    """
    s = str(int(number))
    if len(s) <= 3:
        return '₹ ' + s
    else:
        last3 = s[-3:]
        rest = s[:-3]
        parts = []
        while len(rest) > 2:
            parts.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.append(rest)
        formatted = ','.join(reversed(parts)) + ',' + last3
        return '₹ ' + formatted

def extract_expenditure_data(pdf_file):
    """
    Extracts capital and operational expenditure data from specific tables in a NIRF PDF,
    then calculates and appends the average expenditure over the years.
    
    Args:
        pdf_file (file object): The PDF file uploaded by the user.
        
    Returns:
        pandas.DataFrame: A DataFrame containing the extracted and formatted data.
    """
    try:
        with pdfplumber.open(pdf_file) as pdf:
            # Get College Info from the first page
            first_page_text = pdf.pages[0].extract_text()
            if not first_page_text:
                first_page_text = ""
            name_match = re.search(r'Institute Name:\s*(.*?)\s*\[', first_page_text)
            id_match = re.search(r'\[(IR-[A-Z]-[A-Z]-\d+)\]', first_page_text)
            college_name = name_match.group(1).strip() if name_match else "Unknown"
            college_id = id_match.group(1).strip() if id_match else "Unknown"

            capital_exp = {}
            operational_exp = {}
            
            # Keywords to identify rows within the tables
            capital_keys = ["Library", "New Equipment", "Engineering Workshops", "creation of Capital Assets"]
            operational_keys = ["Salaries", "Maintenance of Academic Infrastructure", "Seminars"]

            # Find and process both expenditure tables
            for page in pdf.pages:
                tables = page.extract_tables()
                if not tables:
                    continue
                
                for table in tables:
                    if not table or len(table) < 2:
                        continue
                    
                    # Check the content of the first column to identify the table type
                    first_col_text = " ".join([str(row[0]) for row in table if row and row[0]])
                    
                    is_capital_table = "Capital Expenditure" in first_col_text
                    is_operational_table = "Operational Expenditure" in first_col_text

                    if not (is_capital_table or is_operational_table):
                        continue

                    # The header with years is the first row containing year-like strings
                    header = []
                    for row in table:
                        if any(re.match(r'\d{4}-\d{2}', str(cell)) for cell in row):
                            header = [str(cell).replace('\n', ' ') if cell else '' for cell in row]
                            break
                    
                    if not header:
                        continue

                    years = [h for h in header if re.match(r'\d{4}-\d{2}', h)]
                    if not years:
                        continue

                    # Now process the rows of the identified table
                    for row in table:
                        if not row or not row[0]:
                            continue
                        
                        row_title = str(row[0]).replace('\n', ' ')
                        
                        target_dict = None
                        keys_to_check = []
                        if is_capital_table:
                            target_dict = capital_exp
                            keys_to_check = capital_keys
                        elif is_operational_table:
                            target_dict = operational_exp
                            keys_to_check = operational_keys

                        # Check if the row title matches any of our keywords
                        if any(key.lower() in row_title.lower() for key in keys_to_check):
                            for year in years:
                                try:
                                    year_col_idx = header.index(year)
                                    if year_col_idx >= len(row) or not row[year_col_idx]: continue

                                    val_str = str(row[year_col_idx]).split('(')[0].strip()
                                    value = int(re.sub(r'[^0-9]', '', val_str))
                                    target_dict[year] = target_dict.get(year, 0) + value
                                except (ValueError, IndexError):
                                    continue
            
            # --- Combine and structure the data ---
            all_years = sorted(list(set(capital_exp.keys()) | set(operational_exp.keys())), reverse=True)
            
            if not all_years:
                return pd.DataFrame()

            rows = []
            for idx, year in enumerate(all_years, 1):
                cap = capital_exp.get(year, 0)
                op = operational_exp.get(year, 0)
                rows.append({
                    "S.No": idx,
                    "College Name": college_name,
                    "College ID": college_id,
                    "Academic Year": year,
                    "Capital Expenditure": format_indian_currency(cap),
                    "Operational Expenditure": format_indian_currency(op),
                    "Total Expenditure": format_indian_currency(cap + op)
                })

            # --- Calculate and add the Average row ---
            avg_cap = np.mean(list(capital_exp.values())) if capital_exp else 0
            avg_op = np.mean(list(operational_exp.values())) if operational_exp else 0
            avg_total = avg_cap + avg_op

            rows.append({
                "S.No": "",
                "College Name": "",
                "College ID": "",
                "Academic Year": "**Average**",
                "Capital Expenditure": format_indian_currency(avg_cap),
                "Operational Expenditure": format_indian_currency(avg_op),
                "Total Expenditure": format_indian_currency(avg_total)
            })

            return pd.DataFrame(rows)

    except Exception as e:
        st.error(f"An error occurred in expenditure extraction: {e}")
        return pd.DataFrame()


def expenditure_tab_ui():
    """
    The Streamlit function to display the UI for the expenditure data extractor.
    """
    st.header("🏛️ NIRF Expenditure Data Extractor")
    st.markdown("Upload one or more NIRF PDF documents to extract expenditure data. This tool is designed to work with PDFs downloaded from the NIRF website.")
    uploaded_pdfs = st.file_uploader("Upload NIRF PDFs", type="pdf", accept_multiple_files=True, key="expenditure_uploader")

    if uploaded_pdfs:
        all_dfs = []
        with st.spinner("Extracting expenditure data from all files..."):
            for pdf in uploaded_pdfs:
                df = extract_expenditure_data(pdf)
                if not df.empty:
                    all_dfs.append(df)

        if all_dfs:
            combined_df = pd.concat(all_dfs, ignore_index=True)
            st.success(f"✅ Extracted data from {len(uploaded_pdfs)} PDF(s)!")

            def highlight_row(s):
                return ['background-color: #FFF4E5; font-weight: bold' if v == '**Average**' else '' for v in s]

            styled_df = combined_df.style.apply(highlight_row, subset=["Academic Year"])
            st.dataframe(styled_df, use_container_width=True)

            # Excel Export
            numeric_df = combined_df[combined_df["Academic Year"] != "**Average**"].copy()
            for col in ["Capital Expenditure", "Operational Expenditure", "Total Expenditure"]:
                if col in numeric_df.columns:
                    # This regex now removes all non-digit characters.
                    numeric_df[col] = numeric_df[col].replace('[^0-9]', '', regex=True).astype(float)

            towrite = io.BytesIO()
            with pd.ExcelWriter(towrite, engine='xlsxwriter') as writer:
                numeric_df.to_excel(writer, index=False, sheet_name="Expenditure Data")
            towrite.seek(0)

            st.download_button(
                label="📥 Download as Excel",
                data=towrite,
                file_name="nirf_expenditure_combined.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
        else:
            st.warning("Could not extract expenditure data from the uploaded PDFs.")


# --- MOCK FUNCTION DEFINITIONS ---
# These functions simulate the data extraction from the separate files you mentioned.
# We will use these for the web scraping tab.

def extract_student_ratio_data(college_code: str) -> Dict:
    """MOCK: Extracts student-to-faculty ratio data for a given college."""
    return {
        'student_ratio_details': '15:1',
        'student_ratio_score': 92.1,
    }

def extract_student_location_data(college_code: str) -> Dict:
    """MOCK: Extracts student location data for a given college."""
    return {
        'student_location_details': '10% outside state',
        'student_location_score': 78.9,
    }

def extract_student_support_data(college_code: str) -> Dict:
    """MOCK: Extracts student support data for a given college."""
    return {
        'student_support_details': 'Multiple scholarships available',
        'student_support_score': 88.0,
    }

def extract_project_funding_data(college_code: str) -> Dict:
    """MOCK: Extracts project funding data for a given college."""
    return {
        'project_funding_details': 'Rs. 5 Crores in research grants',
        'project_funding_score': 90.3,
    }
    
def extract_university_exam_data(college_code: str) -> Dict:
    """MOCK: Extracts university exam data for a given college."""
    return {
        'university_exam_details': '95% pass rate',
        'university_exam_score': 94.5,
    }

def extract_median_salary_data(college_code: str) -> Dict:
    """MOCK: Extracts median salary data for a given college."""
    return {
        'median_salary_details': 'Rs. 7.5 LPA',
        'median_salary_score': 82.7,
    }

def extract_phd_graduated_data(college_code: str) -> Dict:
    """MOCK: Extracts PhD graduated data for a given college."""
    return {
        'phd_graduated_details': '50 PhDs graduated',
        'phd_graduated_score': 75.1,
    }

def extract_placement_data(college_code: str) -> Dict:
    """MOCK: Extracts placement data for a given college."""
    return {
        'placement_details': '85% placement rate',
        'placement_score': 89.9,
    }
    
# --- END MOCK FUNCTIONS ---

# NIRF Website Data Extractor Class
class NIRFDataExtractor:
    def __init__(self):
        self.base_url = "https://www.nirfindia.org"
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
        })

    def extract_from_nirf_url(self, nirf_url: str) -> Dict[str, dict]:
        """Extract all college data from NIRF ranking URL"""
        try:
            st.info(f"🔍 Scraping data from: {nirf_url}")
            
            response = self.session.get(nirf_url, timeout=30)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Try different extraction methods
            college_data = self._extract_from_table(soup)
            
            if not college_data:
                college_data = self._extract_from_text_content(soup)
            
            if not college_data:
                college_data = self._extract_from_scripts(soup)
            
            return college_data
            
        except Exception as e:
            st.error(f"Error scraping NIRF URL {nirf_url}: {e}")
            return {}

    def _extract_from_table(self, soup) -> Dict[str, dict]:
        """Extract data from HTML table structure"""
        college_data = {}
        
        try:
            # Look for table containing ranking data
            tables = soup.find_all('table')
            
            for table in tables:
                rows = table.find_all('tr')
                
                for row in rows:
                    try:
                        cells = row.find_all(['td', 'th'])
                        row_text = ' '.join([cell.get_text(strip=True) for cell in cells])
                        
                        # Look for college code pattern
                        college_code_match = re.search(r'(IR-E-[UCI]-\d+)', row_text)
                        if college_code_match:
                            college_code = college_code_match.group(1)
                            
                            # Updated regex to capture name more accurately
                            name_match = re.search(rf'{re.escape(college_code)}\s*(.*?)(?:\s*\|\s*|\s*\d+\.\d+|More Details|Close|More|Details)', row_text, re.IGNORECASE)
                            college_name = name_match.group(1).strip() if name_match else "Unknown College"
                            college_name = re.sub(r'\s+', ' ', college_name)
                            
                            # Extract scores - look for score patterns
                            scores = self._extract_scores_from_text(row_text)
                            
                            # Extract rank (usually the last number)
                            rank_match = re.search(r'(\d+)\s*$', row_text.strip())
                            rank = int(rank_match.group(1)) if rank_match else None
                            
                            # Extract location (city and state)
                            location = self._extract_location(row_text)
                            
                            # Look for score image in the row
                            score_image_url = self._find_score_image_in_row(row, college_code)
                            
                            college_data[college_code] = {
                                'name': college_name,
                                'code': college_code,
                                'scores': scores,
                                'overall_score': scores.get('overall_score'),
                                'rank': rank,
                                'location': location,
                                'score_image_url': score_image_url,
                                'raw_data': row_text
                            }
                            
                    except Exception as e:
                        continue
            
            return college_data
            
        except Exception as e:
            return {}
    
    def _extract_from_text_content(self, soup) -> Dict[str, dict]:
        """Fallback method to extract from raw text"""
        college_data = {}
        
        try:
            # Get all text content
            text_content = soup.get_text()
            
            # Split into lines and process each line that might contain college data
            lines = text_content.split('\n')
            
            for line in lines:
                line = line.strip()
                if not line:
                    continue
                
                # Look for lines with college codes
                college_code_match = re.search(r'(IR-E-[UCI]-\d+)', line)
                if college_code_match:
                    college_code = college_code_match.group(1)
                    
                    # Updated regex to capture name more accurately
                    name_pattern = rf'{re.escape(college_code)}\s*(.*?)(?:\s*\|\s*|\s*\d+\.\d+|More Details|Close|More|Details|Teaching|Learning|$)'
                    name_match = re.search(name_pattern, line, re.IGNORECASE)
                    college_name = name_match.group(1).strip() if name_match else "Unknown College"
                    college_name = re.sub(r'\s+', ' ', college_name)
                    
                    # Extract scores
                    scores = self._extract_scores_from_text(line)
                    
                    # Extract rank (usually the last number in the line)
                    rank_match = re.search(r'(\d+)\s*$', line.strip())
                    rank = int(rank_match.group(1)) if rank_match else None
                    
                    # Extract location
                    location = self._extract_location(line)
                    
                    college_data[college_code] = {
                        'name': college_name,
                        'code': college_code,
                        'scores': scores,
                        'overall_score': scores.get('overall_score'),
                        'rank': rank,
                        'location': location,
                        'score_image_url': self._construct_image_url(college_code),
                        'raw_data': line
                    }
            
            return college_data
            
        except Exception as e:
                return {}
    
    def _extract_from_scripts(self, soup) -> Dict[str, dict]:
        """Extract from JavaScript data if available"""
        college_data = {}
        
        try:
            scripts = soup.find_all('script')
            
            for script in scripts:
                if script.string:
                    # Look for JSON data in scripts
                    json_matches = re.findall(r'\{[^{}]*"IR-E-[UCI]-\d+"[^{}]*\}', script.string)
                    
                    for match in json_matches:
                        try:
                            data = json.loads(match)
                            # Process JSON data if found
                            # This would need to be customized based on actual JSON structure
                        except Exception:
                            continue
            
            return college_data
            
        except Exception:
            return {}
    
    def _extract_scores_from_text(self, text: str) -> Dict[str, float]:
        """Extract various scores from text"""
        scores = {}
        
        try:
            # Look for different score patterns
            score_patterns = [
                (r'TLR\s*\(100\)[^|]*(\d+\.\d+)', 'tlr_score'),
                (r'RPC\s*\(100\)[^|]*(\d+\.\d+)', 'rpc_score'),
                (r'GO\s*\(100\)[^|]*(\d+\.\d+)', 'go_score'),
                (r'OI\s*\(100\)[^|]*(\d+\.\d+)', 'oi_score'),
                (r'PERCEPTION\s*\(100\)[^|]*(\d+\.\d+)', 'perception_score'),
            ]
            
            for pattern, score_name in score_patterns:
                match = re.search(pattern, text, re.IGNORECASE)
                if match:
                    scores[score_name] = float(match.group(1))
            
            # Look for overall score (usually appears before rank)
            overall_patterns = [
                r'(\d+\.\d+)\s*\|\s*\d+\s*$',  # Pattern: score | rank
                r'(\d+\.\d+)\s+\d+\s*$',        # Pattern: score rank
            ]
            
            for pattern in overall_patterns:
                match = re.search(pattern, text.strip())
                if match:
                    scores['overall_score'] = float(match.group(1))
                    break
            
            return scores
            
        except Exception:
            return {}
    
    def _extract_location(self, text: str) -> Dict[str, str]:
        """Extract city and state from text"""
        location = {'city': '', 'state': ''}
        
        try:
            # Common state patterns
            states = [
                'Andhra Pradesh', 'Arunachal Pradesh', 'Assam', 'Bihar', 'Chhattisgarh', 
                'Goa', 'Gujarat', 'Haryana', 'Himachal Pradesh', 'Jharkhand', 'Karnataka',
                'Kerala', 'Madhya Pradesh', 'Maharashtra', 'Manipur', 'Meghalaya', 
                'Mizoram', 'Nagaland', 'Odisha', 'Punjab', 'Rajasthan', 'Sikkim', 
                'Tamil Nadu', 'Telangana', 'Tripura', 'Uttar Pradesh', 'Uttarakhand',
                'West Bengal', 'Delhi', 'Jammu and Kashmir', 'Puducherry', 'Chandigarh'
            ]
            
            for state in states:
                if state in text:
                    location['state'] = state
                    
                    # Try to find city before state
                    state_index = text.find(state)
                    before_state = text[:state_index].strip()
                    
                    # Look for city pattern (usually the last word/phrase before state)
                    city_match = re.search(r'([A-Za-z\s]+?)\s*\|\s*$', before_state)
                    if city_match:
                        location['city'] = city_match.group(1).strip()
                    
                    break
            
            return location
            
        except Exception:
            return {'city': '', 'state': ''}
    
    def _find_score_image_in_row(self, row_element, college_code: str) -> Optional[str]:
        """Find score image URL in table row"""
        try:
            # Look for img tags in the row
            img_tags = row_element.find_all('img')
            for img in img_tags:
                src = img.get('src', '')
                if any(ext in src.lower() for ext in ['.jpg', '.jpeg', '.png']):
                    if 'score' in src.lower() or college_code in src:
                        return urljoin(self.base_url, src)
            
            # Look for links to images
            links = row_element.find_all('a')
            for link in links:
                href = link.get('href', '')
                if any(ext in href.lower() for ext in ['.jpg', '.jpeg', '.png']):
                    return urljoin(self.base_url, href)
            
            return self._construct_image_url(college_code)
            
        except Exception:
            return None
    
    def _construct_image_url(self, college_code: str) -> Optional[str]:
        """Construct likely image URL for college code"""
        possible_urls = [
            f"https://www.nirfindia.org/2024/EngineeringRanking/{college_code}.jpg",
            f"https://www.nirfindia.org/nirfcdn/2024/images/engineering/{college_code}_score.jpg",
            f"https://www.nirfindia.org/images/rankings/2024/{college_code}.jpg",
            f"https://www.nirfindia.org/Rankings/2024/images/{college_code}.jpg"
        ]
        
        for url in possible_urls:
            if self._url_exists(url):
                return url
        return None
    
    def _url_exists(self, url: str) -> bool:
        """Check if a URL exists"""
        try:
            response = requests.head(url, timeout=5)
            return response.status_code == 200
        except Exception:
            return False

def extract_score_from_image_url(image_url: str, college_code: str) -> Optional[float]:
    """Extract score from image URL using OCR"""
    if not image_url:
        return None
        
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        response = requests.get(image_url, headers=headers, timeout=10)
        response.raise_for_status()
        
        # Convert to PIL Image
        image = Image.open(io.BytesIO(response.content))
        
        # Convert to OpenCV format for better OCR preprocessing
        opencv_image = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
        
        # Image preprocessing for better OCR
        gray = cv2.cvtColor(opencv_image, cv2.COLOR_BGR2GRAY)
        
        # Apply threshold to get better contrast
        _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        
        # Extract text using OCR
        text = pytesseract.image_to_string(thresh, config='--psm 6')
        
        # Look for score patterns
        score_patterns = [
            r"(?:Overall\s*Score|Total\s*Score|Score):\s*(\d+\.?\d*)",
            r"(\d+\.?\d*)\s*(?:out of|/)\s*100",
            r"Score\s*(\d+\.?\d*)",
            r"(\d+\.?\d*)\s*points?",
            r"(\d+\.\d+)(?:\s*\||\s*$)"
        ]
        
        for pattern in score_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                score = float(match.group(1))
                if 0 <= score <= 100:
                    return score
        
        # Fallback: extract any reasonable number
        numbers = re.findall(r'\b\d+\.?\d*\b', text)
        if numbers:
            for num in numbers:
                try:
                    score = float(num)
                    if 0 <= score <= 100:
                        return score
                except ValueError:
                    continue
        
        return None
    except Exception as e:
        st.warning(f"Could not extract score from image for {college_code}: {e}")
        return None


def web_scraper_tab():
    """
    The Streamlit function to display the UI for the NIRF web scraper.
    """
    st.header("🔗 NIRF Website Data Extractor")
    st.markdown("Extract comprehensive college data directly from NIRF ranking websites.")
    
    # Input section
    st.subheader("URL Input")
    default_url = "https://www.nirfindia.org/Rankings/2024/EngineeringRanking.html"
    nirf_url = st.text_input("Enter NIRF Ranking URL", value=default_url, placeholder="https://www.nirfindia.org/Rankings/2024/EngineeringRanking.html")

    # URL validation
    if nirf_url:
        if not nirf_url.startswith(('http://', 'https://')):
            st.error("❌ Please enter a valid URL starting with http:// or https://")
            nirf_url = ""
        elif 'nirfindia.org' not in nirf_url.lower():
            st.warning("⚠️ This doesn't appear to be a NIRF website URL")

    # Additional options
    st.subheader("Extraction Options")
    col1, col2 = st.columns(2)
    with col1:
        include_scores = st.checkbox("Include OCR Score Extraction from Images", value=True)
        extract_detailed_scores = st.checkbox("Extract Detailed Scores (TLR, RPC, GO, OI, PERCEPTION)", value=True)
    with col2:
        include_location = st.checkbox("Extract Location Information", value=True)
        show_raw_data = st.checkbox("Include Raw Data for Debugging", value=False)

    # Process button
    process_btn = st.button("🚀 Extract Data from NIRF Website", type="primary")

    if process_btn and nirf_url:
        st.info(f"🔍 Extracting data from NIRF website...")
        
        extractor = NIRFDataExtractor()
        with st.spinner("Scraping NIRF website..."):
            college_data = extractor.extract_from_nirf_url(nirf_url)
        
        if college_data:
            st.success(f"✅ Found data for {len(college_data)} colleges!")
            
            rows = []
            progress_bar = st.progress(0)
            status_text = st.empty()
            
            for idx, (college_code, data) in enumerate(college_data.items()):
                progress = (idx / len(college_data))
                progress_bar.progress(progress)
                status_text.text(f"Processing college {idx + 1}/{len(college_data)}: {data['name']}")
                
                # --- START: New Data Extraction & Integration ---
                # These functions are mocked and would be replaced with actual implementations
                # once you provide the code for them.
                student_ratio_data = extract_student_ratio_data(college_code)
                student_location_data = extract_student_location_data(college_code)
                student_support_data = extract_student_support_data(college_code)
                project_funding_data = extract_project_funding_data(college_code)
                university_exam_data = extract_university_exam_data(college_code)
                median_salary_data = extract_median_salary_data(college_code)
                phd_data = extract_phd_graduated_data(college_code)
                placement_data = extract_placement_data(college_code)
                # --- END: New Data Extraction & Integration ---
                
                row = {
                    "College Name": data['name'],
                    "College Code": college_code,
                    "NIRF Rank": data.get('rank', ''),
                    "Overall Score": data.get('overall_score', ''),
                    "Program Names": "UG [4 Years Program(s)], PG [2 Year Program(s)]",
                    
                    # Mock data points
                    "Student Ratio Details": student_ratio_data.get('student_ratio_details', ''),
                    "Student Ratio Score": student_ratio_data.get('student_ratio_score', ''),
                    "Student Location Details": student_location_data.get('student_location_details', ''),
                    "Student Location Score": student_location_data.get('student_location_score', ''),
                    "Student Support Details": student_support_data.get('student_support_details', ''),
                    "Student Support Score": student_support_data.get('student_support_score', ''),
                    "Project Funding Details": project_funding_data.get('project_funding_details', ''),
                    "Project Funding Score": project_funding_data.get('project_funding_score', ''),
                    "University Exam Details": university_exam_data.get('university_exam_details', ''),
                    "University Exam Score": university_exam_data.get('university_exam_score', ''),
                    "Median Salary Details": median_salary_data.get('median_salary_details', ''),
                    "Median Salary Score": median_salary_data.get('median_salary_score', ''),
                    "PhD Data Details": phd_data.get('phd_graduated_details', ''),
                    "PhD Data Score": phd_data.get('phd_graduated_score', ''),
                    "Placement Details": placement_data.get('placement_details', ''),
                    "Placement Score": placement_data.get('placement_score', ''),
                }

                if include_location and data.get('location'):
                    location = data['location']
                    row.update({
                        "City": location.get('city', ''),
                        "State": location.get('state', ''),
                    })
                
                ocr_score = None
                if include_scores and data.get('score_image_url'):
                    status_text.text(f"Extracting OCR score for {data['name']}...")
                    ocr_score = extract_score_from_image_url(data['score_image_url'], college_code)
                    row["OCR Extracted Score"] = ocr_score if ocr_score is not None else ""
                    row["Score Image URL"] = data['score_image_url']
                
                if show_raw_data:
                    row["Raw Data"] = data.get('raw_data', '')
                
                rows.append(row)
            
            progress_bar.progress(1.0)
            status_text.text("Processing complete!")
            
            final_df = pd.DataFrame(rows)
            
            if 'NIRF Rank' in final_df.columns:
                final_df = final_df.sort_values('NIRF Rank', na_position='last')
            
            st.subheader("📊 Extracted College Data")
            st.dataframe(final_df, use_container_width=True)
            
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("Total Colleges", len(final_df))
            with col2:
                ranks_available = final_df["NIRF Rank"].notna().sum()
                st.metric("Ranked Colleges", ranks_available)
            with col3:
                if "Overall Score" in final_df.columns:
                    avg_score = final_df["Overall Score"].mean() if final_df["Overall Score"].notna().sum() > 0 else 0
                    st.metric("Average Score", f"{avg_score:.2f}" if avg_score > 0 else "N/A")
                else:
                    st.metric("Average Score", "N/A")
            with col4:
                if "Overall Score" in final_df.columns:
                    max_score = final_df["Overall Score"].max() if final_df["Overall Score"].notna().sum() > 0 else 0
                    st.metric("Highest Score", f"{max_score:.2f}" if max_score > 0 else "N/A")
                else:
                    st.metric("Highest Score", "N/A")
            
            if ranks_available > 0:
                st.subheader("🏆 Top 10 Colleges")
                top_10 = final_df.head(10)[["College Name", "NIRF Rank", "Overall Score", "City", "State"]].copy()
                st.dataframe(top_10, use_container_width=True)
            
            try:
                excel_buffer = BytesIO()
                with pd.ExcelWriter(excel_buffer, engine="openpyxl") as writer:
                    final_df.to_excel(writer, index=False, sheet_name="NIRF College Data")
                    
                    if ranks_available > 0:
                        summary_data = []
                        for _, row in final_df.head(50).iterrows():
                            summary_data.append({
                                "Rank": row.get("NIRF Rank", ""),
                                "College Name": row["College Name"],
                                "Overall Score": row.get("Overall Score", ""),
                                "State": row.get("State", "")
                            })
                        summary_df = pd.DataFrame(summary_data)
                        summary_df.to_excel(writer, index=False, sheet_name="Top 50 Summary")
                    
                    if include_location and "State" in final_df.columns:
                        state_summary = final_df.groupby("State").agg({
                            "College Name": "count",
                            "Overall Score": "mean"
                        }).rename(columns={
                            "College Name": "Number of Colleges",
                            "Overall Score": "Average Score"
                        }).round(2)
                        state_summary = state_summary.sort_values("Number of Colleges", ascending=False)
                        state_summary.to_excel(writer, sheet_name="State-wise Analysis")
                
                excel_data = excel_buffer.getvalue()
                
                st.download_button(
                    label="📥 Download Complete Excel Report",
                    data=excel_data,
                    file_name=f"nirf_ranking_data_{pd.Timestamp.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                )
                
            except Exception as e:
                st.error(f"❌ Error creating Excel file: {e}")
                
        else:
            st.error("❌ No data could be extracted from the provided URL. Please check if the URL is correct and accessible.")

    elif process_btn:
        st.warning("⚠️ Please enter a valid NIRF website URL.")

    with st.expander("ℹ️ How to use this tool"):
        st.markdown("""
        ### 🔄 NIRF Website Data Extraction Process
        
        1. **Enter NIRF URL**: Paste the NIRF ranking page URL (e.g., Engineering Rankings 2024)
        
        2. **Configure Options**: 
           - Choose whether to extract scores from images using OCR
           - Select detailed score extraction (TLR, RPC, GO, OI, PERCEPTION)
           - Include location information (City, State)
           - Show raw data for debugging
        
        3. **Extract Data**: Click the extraction button to automatically:
           - Scrape the NIRF website
           - Parse college information, codes, names, and scores
           - Extract rankings and detailed metrics
           - Download and process score images using OCR
           - Generate comprehensive Excel reports
        
        ### 📊 Data Extracted:
        - **College Code**: Official NIRF college identifier (IR-E-U-XXXX format)
        - **College Name**: Full institution name
        - **NIRF Rank**: Official ranking position
        - **Overall Score**: Composite NIRF score
        - **Detailed Scores**: Individual parameter scores (TLR, RPC, GO, OI, PERCEPTION)
        - **Location**: City and State information
        - **OCR Scores**: Scores extracted from images using OCR technology
        
        ### 🎯 Supported NIRF Categories:
        - Engineering Rankings
        - Overall Rankings  
        - Medical Rankings
        - Management Rankings
        - Pharmacy Rankings
        - Law Rankings
        - Architecture Rankings
        
        ### 📋 Example URLs:
        ```
        [https://www.nirfindia.org/Rankings/2024/EngineeringRanking.html](https://www.nirfindia.org/Rankings/2024/EngineeringRanking.html)
        [https://www.nirfindia.org/Rankings/2024/OverallRanking.html](https://www.nirfindia.org/Rankings/2024/OverallRanking.html)
        [https://www.nirfindia.org/Rankings/2024/MedicalRanking.html](https://www.nirfindia.org/Rankings/2024/MedicalRanking.html)
        ```
        
        ### 🔧 Technical Features:
        - **Smart Web Scraping**: Multiple parsing strategies for robust data extraction
        - **OCR Integration**: Extract scores from JPG/PNG images automatically
        - **Data Validation**: Ensures extracted data quality and consistency
        - **Multiple Export Formats**: Excel with multiple sheets for different analyses
        - **Progress Tracking**: Real-time updates on extraction progress
        - **Error Handling**: Graceful handling of network issues and parsing errors
        """)

    st.subheader("🚀 Additional Analysis")
    if st.button("🔍 Analyze Different NIRF Category"):
        st.info("Change the URL above to analyze different NIRF ranking categories:")
        st.write("- **Engineering**: /Rankings/2024/EngineeringRanking.html")
        st.write("- **Overall**: /Rankings/2024/OverallRanking.html") 
        st.write("- **Medical**: /Rankings/2024/MedicalRanking.html")
        st.write("- **Management**: /Rankings/2024/ManagementRanking.html")
        st.write("- **Pharmacy**: /Rankings/2024/PharmacyRanking.html")


# Main application logic
st.set_page_config(page_title="NIRF Data Extractor", layout="wide")
st.title("🎓 NIRF Data Extractor App")
st.markdown("A multi-functional tool for analyzing college data from NIRF reports.")

# Main navigation menu
st.sidebar.title("Select a Feature")
selected_feature = st.sidebar.radio(
    "Choose your data source:",
    ["Scrape from NIRF Website", "Expenditure from PDF"]
)

if selected_feature == "Scrape from NIRF Website":
    web_scraper_tab()
elif selected_feature == "Expenditure from PDF":
    expenditure_tab_ui()

# Footer
st.markdown("---")
st.markdown("**🎓 NIRF Data Extractor** - A comprehensive tool for analyzing NIRF ranking data from websites and PDFs.")
