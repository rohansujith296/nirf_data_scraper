import streamlit as st
import pandas as pd
import pdfplumber
import re
import io

def extract_college_info(text):
    """
    A simple mock function to extract college name and code.
    This would typically be a more robust function in your full app.
    """
    name_match = re.search(r'Institute Name:\s*(.*?)\s*\[', text)
    id_match = re.search(r'\[(IR-[A-Z]-[A-Z]-\d+)\]', text)
    college_name = name_match.group(1).strip() if name_match else "Unknown College"
    college_code = id_match.group(1).strip() if id_match else "Unknown Code"
    return college_name, college_code

def extract_program_data(pdf_file):
    """
    Extracts sanctioned intake, actual student strength,
    and adds Ph.D. pursuing data (Full Time, Part Time, Total).
    """
    sanctioned_intake = {}
    total_students = {}
    phd_full_time = 0
    phd_part_time = 0

    try:
        with pdfplumber.open(pdf_file) as pdf:
            first_page_text = pdf.pages[0].extract_text() or ""
            college_name, college_code = extract_college_info(first_page_text)

            for page in pdf.pages:
                tables = page.find_tables() or []
                if not tables:
                    continue

                for table_obj in tables:
                    table = table_obj.extract()
                    if not table or not table[0]:
                        continue
                    
                    top_of_crop_area = max(0, table_obj.bbox[1] - 20)
                    text_above_table = (
                        page.crop((0, top_of_crop_area, page.width, table_obj.bbox[1]))
                        .extract_text()
                        or ""
                    )
                    header = [str(cell).replace('\n', ' ') if cell else '' for cell in table[0]]

                    # --- Sanctioned Intake Table ---
                    if "Sanctioned (Approved) Intake" in text_above_table:
                        year_indices = {
                            year: i for i, year in enumerate(header)
                            if re.match(r"\d{4}-\d{2}", str(year).strip())
                        }
                        if year_indices:
                            for row in table[1:]:
                                program_name = str(row[0]).replace('\n', ' ').strip()
                                if program_name.startswith(("UG [", "PG [", "UG (", "PG (")):
                                    total_intake = sum(
                                        int(str(row[idx]).replace(',', ''))
                                        for idx in year_indices.values()
                                        if idx < len(row)
                                        and str(row[idx]).strip().replace(',', '').isdigit()
                                    )
                                    sanctioned_intake[program_name] = total_intake

                    # --- Total Actual Student Strength Table ---
                    if "Total Actual Student Strength" in text_above_table:
                        if "Total Students" in header:
                            total_students_col_idx = header.index("Total Students")
                            for row in table[1:]:
                                program_name = str(row[0]).replace('\n', ' ').strip()
                                if program_name.startswith(("UG [", "PG [", "UG (", "PG (")):
                                    if total_students_col_idx < len(row):
                                        total_val = str(row[total_students_col_idx]).strip().replace(',', '')
                                        if total_val.isdigit():
                                            total_students[program_name] = int(total_val)

                    # --- Ph.D. Pursuing Students Table ---
                    tbl_text = page.crop(table_obj.bbox).extract_text() or ""
                    if "ph.d (student pursuing doctoral program" in tbl_text.lower():
                        for ln in tbl_text.splitlines():
                            if "Full Time" in ln:
                                nums = re.findall(r"\d+", ln)
                                if nums:
                                    phd_full_time = int(nums[0])
                            if "Part Time" in ln:
                                nums = re.findall(r"\d+", ln)
                                if nums:
                                    phd_part_time = int(nums[0])

            # --- Combine Data ---
            lines = []
            all_programs = sorted(list(set(sanctioned_intake.keys()) | set(total_students.keys())))

            for prog in all_programs:
                intake = sanctioned_intake.get(prog, 0)
                students = total_students.get(prog, 0)
                lines.append({
                    "CollegeName": college_name,
                    "CollegeCode": college_code,
                    "ProgramName": prog,
                    "SanctionedIntake": intake,
                    "Enrolled students": students,
                    "FullTimePhD": "-",      # Placeholder
                    "PartTimePhD": "-",      # Placeholder
                    " Enrolled PhDStudents": "-" # Placeholder
                })

            # Add Ph.D Program row
            if phd_full_time or phd_part_time:
                lines.append({
                    "CollegeName": college_name,
                    "CollegeCode": college_code,
                    "ProgramName": "Ph.D Program",
                    "SanctionedIntake": "-",
                    "TotalStudents": phd_full_time + phd_part_time,
                    "FullTimePhD": phd_full_time,
                    "PartTimePhD": phd_part_time,
                    "TotalPhDStudents": phd_full_time + phd_part_time
                })

            if not lines:
                return pd.DataFrame()
            
            df = pd.DataFrame(lines)
            df.insert(0, 'SNo', range(1, 1 + len(df)))
            return df

    except Exception as e:
        st.error(f"An error occurred during Student Strength extraction: {e}")
        return pd.DataFrame()

# Main Streamlit App
st.set_page_config(page_title="PDF Data Summarizer", layout="wide")
st.title("📄 PDF Data Summarizer")
st.markdown("Upload a NIRF PDF to see the summarized data.")

uploaded_file = st.file_uploader("Choose a PDF file", type=["pdf"])

if uploaded_file:
    with st.spinner("Processing PDF..."):
        # Process the full DataFrame first
        full_df = extract_program_data(uploaded_file)
    
    if not full_df.empty:
        # FIX: Convert relevant columns to numeric before summing to handle mixed types
        full_df['SanctionedIntake'] = pd.to_numeric(full_df['SanctionedIntake'], errors='coerce')
        full_df['Enrolled students'] = pd.to_numeric(full_df['Enrolled students'], errors='coerce')
        full_df['FullTimePhD'] = pd.to_numeric(full_df['FullTimePhD'], errors='coerce')
        full_df['PartTimePhD'] = pd.to_numeric(full_df['PartTimePhD'], errors='coerce')

        # Calculate the requested sums.
        sanctioned_intake_sum = int(full_df['SanctionedIntake'].sum())
        total_students_sum = int(full_df['Enrolled students'].sum())
        phd_sum = int(full_df['FullTimePhD'].sum()) + int(full_df['PartTimePhD'].sum())
        
        # Create a new DataFrame for the summary table
        summary_data = {
            'Sanctioned Intake (sum)': [sanctioned_intake_sum],
            'Total Students (sum)': [total_students_sum],
            'PhD (sum)': [phd_sum]
        }
        
        df_summary = pd.DataFrame(summary_data)
        
        st.success("Summary data extracted successfully!")
        st.write("### Extracted Summary")
        st.table(df_summary)
        
        st.write("### Raw Extracted Data")
        st.dataframe(full_df)
    else:
        st.warning("Could not extract data from the PDF. Please check the file format.")
