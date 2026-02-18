import streamlit as st
import pdfplumber
import pandas as pd
import io
import re

def extract_student_support_data(pdf_file):
    """
    Extracts student financial support and demographic data from a NIRF PDF.

    This function locates the 'Total Actual Student Strength' table and extracts data
    related to economically backward, socially challenged, and fee reimbursement status
    for students in each program.

    Args:
        pdf_file: A file-like object representing the uploaded PDF.

    Returns:
        A pandas DataFrame with the extracted data. Returns an empty
        DataFrame if the target table or columns are not found.
    """
    try:
        with pdfplumber.open(pdf_file) as pdf:
            first_page_text = pdf.pages[0].extract_text()
            college_name_match = re.search(r"Institute Name:\s*(.*?)\s*\[", first_page_text)
            college_id_match = re.search(r"\[(IR-[A-Z]-[A-Z]-\d+)\]", first_page_text)
            
            college_name = college_name_match.group(1).strip() if college_name_match else "Unknown"
            college_id = college_id_match.group(1).strip() if college_id_match else "Unknown"

            data = []
            s_no = 1
            table_found = False

            for page in pdf.pages:
                if table_found:
                    break
                
                tables = page.extract_tables()
                for table in tables:
                    if not table:
                        continue

                    # Clean header row, merging multi-line cells for reliable matching.
                    header = [str(cell).replace('\n', ' ') if cell else '' for cell in table[0]]

                    # Define the headers we need to find in the table.
                    required_headers = [
                        'Total Students',
                        'Economically Backward (Including male & female)',
                        'Socially Challenged (SC+ST+OBC Including male & female)',
                        'No. of students receiving full tuition fee reimbursement from the State and Central Government',
                        'No. of students receiving full tuition fee reimbursement from Institution Funds',
                        'No. of students receiving full tuition fee reimbursement from the Private Bodies',
                        'No. of students who are not receiving full tuition fee reimbursement'
                    ]
                    
                    # Check if all required headers are present.
                    if all(h in header for h in required_headers):
                        table_found = True
                        
                        try:
                            # Get column indices for the required data.
                            program_col_idx = 0
                            total_students_col_idx = header.index(required_headers[0])
                            eb_col_idx = header.index(required_headers[1])
                            sc_col_idx = header.index(required_headers[2])
                            gov_fee_col_idx = header.index(required_headers[3])
                            inst_fee_col_idx = header.index(required_headers[4])
                            pvt_fee_col_idx = header.index(required_headers[5])
                            no_fee_col_idx = header.index(required_headers[6])
                        except ValueError:
                            continue

                        # Process rows in the found table.
                        for row in table[1:]:
                            program_name_raw = row[program_col_idx]
                            if not program_name_raw or not program_name_raw.strip():
                                continue
                            
                            program_name = program_name_raw.replace('\n', ' ').strip()

                            if program_name.startswith("UG [") or program_name.startswith("PG ["):
                                try:
                                    # Extract data, clean it, and convert to integer.
                                    total_students = int(row[total_students_col_idx].replace(',', '').strip())
                                    eb_count = int(row[eb_col_idx].replace(',', '').strip())
                                    sc_count = int(row[sc_col_idx].replace(',', '').strip())
                                    gov_fee = int(row[gov_fee_col_idx].replace(',', '').strip())
                                    inst_fee = int(row[inst_fee_col_idx].replace(',', '').strip())
                                    pvt_fee = int(row[pvt_fee_col_idx].replace(',', '').strip())
                                    no_fee = int(row[no_fee_col_idx].replace(',', '').strip())

                                    data.append({
                                        "S.No": s_no,
                                        "College Name": college_name,
                                        "College ID": college_id,
                                        "Program": program_name,
                                        "Total Students": total_students,
                                        "Economically Backward": eb_count,
                                        "Socially Challenged (SC+ST+OBC)": sc_count,
                                        "Reimbursed by Govt.": gov_fee,
                                        "Reimbursed by Institution": inst_fee,
                                        "Reimbursed by Private Bodies": pvt_fee,
                                        "Not Reimbursed": no_fee
                                    })
                                    s_no += 1
                                except (ValueError, TypeError, IndexError):
                                    continue
                        if table_found:
                            break
    except Exception as e:
        st.error(f"An error occurred while processing the PDF: {e}")
        return pd.DataFrame()

    return pd.DataFrame(data)

def add_totals_row(df):
    """
    Add a totals row to the dataframe that sums all numeric columns.
    
    Args:
        df: pandas DataFrame with student support data
        
    Returns:
        DataFrame with totals row appended
    """
    if df.empty:
        return df
    
    # Calculate totals for numeric columns
    totals = {
        "S.No": "",
        "College Name": df["College Name"].iloc[0] if len(df) > 0 else "",
        "College ID": df["College ID"].iloc[0] if len(df) > 0 else "",
        "Program": "TOTAL",
        "Total Students": df["Total Students"].sum(),
        "Economically Backward": df["Economically Backward"].sum(),
        "Socially Challenged (SC+ST+OBC)": df["Socially Challenged (SC+ST+OBC)"].sum(),
        "Reimbursed by Govt.": df["Reimbursed by Govt."].sum(),
        "Reimbursed by Institution": df["Reimbursed by Institution"].sum(),
        "Reimbursed by Private Bodies": df["Reimbursed by Private Bodies"].sum(),
        "Not Reimbursed": df["Not Reimbursed"].sum()
    }
    
    # Create a DataFrame from the totals dictionary
    totals_df = pd.DataFrame([totals])
    
    # Concatenate original dataframe with totals row
    result_df = pd.concat([df, totals_df], ignore_index=True)
    
    return result_df

def main():
    """
    Main Streamlit application
    """
    # Page configuration
    st.set_page_config(
        page_title="Student Support Data Extractor",
        page_icon="📊",
        layout="wide"
    )
    
    # Title and description
    st.title("📊 NIRF Student Support & Fee Status Extractor")
    st.markdown("""
    This tool extracts student support and fee reimbursement data from NIRF PDF reports.
    
    **Features:**
    - Extract data for all UG and PG programs
    - Total students count for each program
    - Automatic calculation of totals
    - Export to Excel with formatting
    - Support for multiple PDFs
    """)
    
    st.divider()
    
    # File uploader
    st.subheader("📤 Upload PDF Files")
    uploaded_pdfs = st.file_uploader(
        "Upload one or more NIRF PDF files",
        type="pdf",
        accept_multiple_files=True,
        help="You can upload multiple PDF files at once"
    )

    if uploaded_pdfs:
        st.info(f"📁 {len(uploaded_pdfs)} file(s) uploaded")
        
        all_data = []
        
        with st.spinner("🔄 Extracting data from PDF(s)... Please wait..."):
            for idx, pdf_file in enumerate(uploaded_pdfs):
                st.write(f"Processing: **{pdf_file.name}**")
                pdf_file.seek(0)
                df = extract_student_support_data(pdf_file)
                
                if not df.empty:
                    # Add totals row for each PDF
                    df_with_totals = add_totals_row(df)
                    all_data.append(df_with_totals)
                    st.success(f"✅ Extracted {len(df)} programs from {pdf_file.name}")
                else:
                    st.warning(f"⚠️ No data found in {pdf_file.name}")

        if all_data:
            st.divider()
            st.subheader("📋 Extracted Data")
            
            # Combine all dataframes
            final_df = pd.concat(all_data, ignore_index=True)
            
            # Display summary statistics
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("Total Programs", len(final_df[final_df['Program'] != 'TOTAL']))
            with col2:
                st.metric("Total Colleges", final_df['College ID'].nunique())
            with col3:
                total_students = final_df[final_df['Program'] == 'TOTAL']['Total Students'].sum()
                st.metric("Total Students", f"{int(total_students):,}")
            with col4:
                total_eb = final_df[final_df['Program'] == 'TOTAL']['Economically Backward'].sum()
                st.metric("Total Econ. Backward", f"{int(total_eb):,}")
            
            st.divider()
            
            # Display the dataframe with custom styling
            st.write("### 📊 Complete Data Table")
            
            def highlight_totals(row):
                if row['Program'] == 'TOTAL':
                    return ['background-color: #FFE5B4; font-weight: bold'] * len(row)
                return [''] * len(row)
            
            styled_df = final_df.style.apply(highlight_totals, axis=1).format({
                'Total Students': '{:,.0f}',
                'Economically Backward': '{:,.0f}',
                'Socially Challenged (SC+ST+OBC)': '{:,.0f}',
                'Reimbursed by Govt.': '{:,.0f}',
                'Reimbursed by Institution': '{:,.0f}',
                'Reimbursed by Private Bodies': '{:,.0f}',
                'Not Reimbursed': '{:,.0f}'
            })
            st.dataframe(styled_df, use_container_width=True, height=400)
            
            st.divider()
            
            # Download section
            st.subheader("💾 Download Options")
            
            col1, col2 = st.columns(2)
            
            with col1:
                # Excel download
                towrite = io.BytesIO()
                with pd.ExcelWriter(towrite, engine='xlsxwriter') as writer:
                    final_df.to_excel(writer, index=False, sheet_name="Student Support")
                    
                    # Format the Excel file to highlight totals row
                    workbook = writer.book
                    worksheet = writer.sheets["Student Support"]
                    
                    # Create formats
                    totals_format = workbook.add_format({
                        'bold': True,
                        'bg_color': '#FFE5B4',
                        'border': 1,
                        'num_format': '#,##0'
                    })
                    
                    header_format = workbook.add_format({
                        'bold': True,
                        'bg_color': '#4472C4',
                        'font_color': 'white',
                        'border': 1,
                        'align': 'center',
                        'valign': 'vcenter'
                    })
                    
                    number_format = workbook.add_format({
                        'num_format': '#,##0',
                        'border': 1
                    })
                    
                    # Apply header format
                    for col_num, value in enumerate(final_df.columns.values):
                        worksheet.write(0, col_num, value, header_format)
                    
                    # Apply number formatting to numeric columns
                    numeric_cols = ['Total Students', 'Economically Backward', 
                                   'Socially Challenged (SC+ST+OBC)', 'Reimbursed by Govt.',
                                   'Reimbursed by Institution', 'Reimbursed by Private Bodies',
                                   'Not Reimbursed']
                    
                    for idx, row in final_df.iterrows():
                        if row['Program'] == 'TOTAL':
                            # Format totals row
                            for col_num in range(len(final_df.columns)):
                                worksheet.write(idx + 1, col_num, row.iloc[col_num], totals_format)
                        else:
                            # Format regular rows - apply number format to numeric columns
                            for col_num, col_name in enumerate(final_df.columns):
                                if col_name in numeric_cols:
                                    worksheet.write(idx + 1, col_num, row[col_name], number_format)
                    
                    # Adjust column widths
                    worksheet.set_column('A:A', 8)   # S.No
                    worksheet.set_column('B:B', 40)  # College Name
                    worksheet.set_column('C:C', 20)  # College ID
                    worksheet.set_column('D:D', 50)  # Program
                    worksheet.set_column('E:K', 20)  # Numeric columns
                    
                towrite.seek(0)

                st.download_button(
                    label="📥 Download Excel File",
                    data=towrite,
                    file_name="student_support_extracted.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True
                )
            
            with col2:
                # CSV download
                csv = final_df.to_csv(index=False).encode('utf-8')
                st.download_button(
                    label="📥 Download CSV File",
                    data=csv,
                    file_name="student_support_extracted.csv",
                    mime="text/csv",
                    use_container_width=True
                )
            
            # Show sample of totals
            st.divider()
            st.subheader("📈 Summary by College")
            totals_only = final_df[final_df['Program'] == 'TOTAL'].copy()
            if not totals_only.empty:
                # Format the totals display
                totals_styled = totals_only.style.format({
                    'Total Students': '{:,.0f}',
                    'Economically Backward': '{:,.0f}',
                    'Socially Challenged (SC+ST+OBC)': '{:,.0f}',
                    'Reimbursed by Govt.': '{:,.0f}',
                    'Reimbursed by Institution': '{:,.0f}',
                    'Reimbursed by Private Bodies': '{:,.0f}',
                    'Not Reimbursed': '{:,.0f}'
                })
                st.dataframe(totals_styled, use_container_width=True, hide_index=True)
            
        else:
            st.error("❌ Could not extract any data from the uploaded PDF(s). Please check the file format.")
    else:
        st.info("👆 Please upload one or more PDF files to begin extraction")
        
        # Instructions
        with st.expander("📖 How to use this tool"):
            st.markdown("""
            ### Instructions:
            
            1. **Upload PDF Files**: Click on the file uploader and select one or more NIRF PDF reports
            2. **Wait for Processing**: The tool will automatically extract data from all uploaded files
            3. **Review Data**: Check the extracted data in the table below
            4. **Download**: Use the download buttons to save the data as Excel or CSV
            
            ### Data Extracted:
            - College Name and ID
            - Program details (UG/PG)
            - **Total Students** in each program
            - Economically Backward students count
            - Socially Challenged students count (SC+ST+OBC)
            - Fee reimbursement details (Government, Institution, Private)
            - Students not receiving reimbursement
            
            ### Features:
            - **Automatic Totals**: The tool calculates totals for each college automatically
            - **Total Students Column**: Shows the total number of students in each program
            - **Formatted Excel**: Downloaded Excel files include formatting and highlighting
            - **Multiple Files**: Process multiple PDFs in one go
            - **Summary Statistics**: View totals across all colleges
            """)

if __name__ == "__main__":
    main()