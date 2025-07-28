import streamlit as st
import pdfplumber
import pandas as pd
import io
import re
from collections import namedtuple
from sample import extract_pdf_links_from_url
import requests

ProgramLine = namedtuple('ProgramLine', [
    'SNo', 'CollegeName', 'CollegeCode', 'ProgramName', 'SanctionedIntake', 'TotalStudents'
])

def extract_college_info(text):
    college_name_match = re.search(r"Institute Name:\s*(.*?)\s*\[", text)
    college_code_match = re.search(r"\[(IR-.*?)]", text)

    college_name = college_name_match.group(1).strip() if college_name_match else "Not Found"
    college_code = college_code_match.group(1).strip() if college_code_match else "Not Found"

    return college_name, college_code

def extract_program_data(pdf_file):
    lines = []
    s_no = 1

    sanctioned_dict = {}
    total_students_dict = {}

    with pdfplumber.open(pdf_file) as pdf:
        text = pdf.pages[0].extract_text()
        college_name, college_code = extract_college_info(text)

        program_names = []

        for page in pdf.pages[:1]:  # Only first page
            tables = page.extract_tables()

            for table in tables:
                if not table or len(table) < 2:
                    continue

                header = [cell.strip() if cell else "" for cell in table[0]]

                # ----- Sanctioned Intake -----
                if "Academic Year" in header[0]:
                    for row in table[1:]:
                        first_cell = row[0].strip() if row[0] else ""

                        if re.match(r"^\d{4}-\d{2}$", first_cell):
                            continue

                        prog_name = first_cell
                        program_names.append(prog_name)

                        values = []
                        for cell in row[1:5]:
                            if cell and cell.strip() != "-":
                                try:
                                    values.append(int(cell.strip()))
                                except:
                                    continue
                        sanctioned_dict[prog_name] = sum(values)

                # ----- Total Students Extraction (Your logic preserved) -----
                elif "Total Students" in header:
                    try:
                        prog_col_idx = next(i for i, col in enumerate(header) if "All programs" in col or "Program(s)" in col)
                        total_students_idx = next(i for i, col in enumerate(header) if "Total Students" in col)
                    except StopIteration:
                        continue

                    for row in table[1:]:
                        if len(row) <= max(prog_col_idx, total_students_idx):
                            continue

                        prog_cell = row[prog_col_idx]
                        total_students_cell = row[total_students_idx]

                        if prog_cell is None or prog_cell.strip() == "":
                            continue

                        prog_name_raw = prog_cell.strip()

                        for prog_std in program_names:
                            if prog_name_raw.startswith(prog_std.split()[0]) and len(prog_std.split()[0]) >= 2:
                                try:
                                    val = total_students_cell
                                    total_students = int(val.replace(",", "").strip()) if val else 0
                                except:
                                    total_students = 0

                                if prog_std in total_students_dict:
                                    total_students_dict[prog_std] += total_students
                                else:
                                    total_students_dict[prog_std] = total_students

        for prog in program_names:
            sanctioned = sanctioned_dict.get(prog, 0)
            total_students = total_students_dict.get(prog, 0)

            line = ProgramLine(
                s_no,
                college_name,
                college_code,
                prog,
                sanctioned,
                total_students
            )
            lines.append(line)
            s_no += 1

    df = pd.DataFrame(lines)
    return df

# Streamlit App
st.title("📊 NIRF PDF Extractor (Multiple PDFs Supported)")

uploaded_files = st.file_uploader("Upload NIRF PDFs", type=["pdf"], accept_multiple_files=True)
url_input = st.text_input("🔗 Enter NIRF Website URL:")

if uploaded_files:
    combined_df = pd.DataFrame()

    for uploaded_file in uploaded_files:
        df = extract_program_data(uploaded_file)
        combined_df = pd.concat([combined_df, df], ignore_index=True)

    st.subheader("Extracted Program-wise Data (All PDFs)")
    st.dataframe(combined_df)

    # Export combined data to Excel
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        combined_df.to_excel(writer, index=False, sheet_name="Combined Program Data")
    processed_data = output.getvalue()

    st.download_button(
        label="📥 Download Combined Excel",
        data=processed_data,
        file_name="nirf_combined_program_data.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
elif url_input:
    try:
        pdf_links = extract_pdf_links_from_url(url_input)
        combined_df = pd.DataFrame()

        for pdf_link in pdf_links:
            response = requests.get(pdf_link)
            if response.status_code == 200:
                pdf_file = io.BytesIO(response.content)
                df = extract_program_data(pdf_file)
                combined_df = pd.concat([combined_df, df], ignore_index=True)

        st.subheader("Extracted Program-wise Data from URL")
        st.dataframe(combined_df)
 

    # Export combined data to Excel
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            combined_df.to_excel(writer, index=False, sheet_name="Combined Program Data")
            processed_data = output.getvalue()

        st.download_button(
        label="📥 Download Combined Excel",
        data=processed_data,
        file_name="nirf_combined_program_data.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
    except (requests.exceptions.RequestException, ValueError) as e:
        st.error(f"Error: {e}")






