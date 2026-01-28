import multiprocessing
multiprocessing.freeze_support()


import streamlit as st
import pandas as pd
from main import run_bhulekh_pipeline,main

import tempfile
import os


DISTRICT_MAP = {
    "Chandrapur": "13"
}

TALUKA_MAP = {
    "Pombhurna": "10"
}

VILLAGE_MAP = {
    "Dongarhaldi 1": "271300100164010000",
    "Dongarhaldi2": "271300100164040000",
    "Dongarhaldi 3": "271300100164720000"
}


st.set_page_config(page_title="Time is money")

st.title("📄 Data Extracter ")


def batch_progress_callback(srno, done, total):
    percent = int((done / total) * 100)
    progress.progress(percent)
    status.text(f"🔄 Processing Sr.No = {srno} ({done + 1}/{total})")

# -------------------------------
# MODE SWITCH
# -------------------------------
mode = st.radio(
    "Select Mode",
    ["Single Record", "CSV Batch"],
    horizontal=True
)

progress = st.progress(0)
status = st.empty()

# =========================================================
# 🔹 SINGLE RECORD MODE
# =========================================================
if mode == "Single Record":

    district = st.selectbox("District", list(DISTRICT_MAP.keys()))
    taluka = st.selectbox("Taluka", list(TALUKA_MAP.keys()))
    village = st.selectbox("Village", list(VILLAGE_MAP.keys()))
    survey_no = st.text_input("Survey No", value="6")

    if st.button("Fetch Record"):
        try:
            status.text("🚀 Launching browser…")
            progress.progress(10)

            with st.spinner("Submitting form & solving captcha…"):
                result = run_bhulekh_pipeline(
                    district_value=district,
                    taluka_value=taluka,
                    village_value=village,
                    survey_no=survey_no
                )

            progress.progress(80)
            status.text("📄 Parsing OCR output…")

            progress.progress(100)

            if "error" in result:
                st.error(result["error"])
                st.stop()

            st.success("✅ Record extracted successfully")

            # -------------------------------
            # TABLE OUTPUT
            # -------------------------------
            rows = []
            for n in result.get("normal_names", []):
                rows.append({"Type": "Normal", "Name": n})
            for n in result.get("crossed_names", []):
                rows.append({"Type": "Crossed", "Name": n})

            st.subheader("👤 Occupant Names")
            st.dataframe(pd.DataFrame(rows), use_container_width=True)

            st.subheader("📐 Area Details")
            st.table(pd.DataFrame([{
                "Khata No": result.get("khata_no"),
                "Total Area": result.get("total_area")
            }]))

        except Exception as e:
            st.error(f"❌ Unexpected error: {e}")

# =========================================================
# 🔹 CSV BATCH MODE
# =========================================================
else:
    uploaded_file = st.file_uploader("Upload Input CSV", type=["csv"])

    if uploaded_file and st.button("Run Batch Processing"):
        try:
            progress.progress(5)
            status.text("📤 Saving uploaded CSV…")

            with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as tmp:
                tmp.write(uploaded_file.read())
                input_csv_path = tmp.name

            progress.progress(10)
            status.text("🚀 Starting batch processing…")

            with st.spinner("Processing rows (this may take time)…"):
                output_csv_path = main(
                    input_csv_path,
                    progress_cb=batch_progress_callback
                )

            progress.progress(100)
            status.text("✅ Batch completed")

            st.success("Batch processing completed")

            with open(output_csv_path, "rb") as f:
                st.download_button(
                    label="⬇ Download Output CSV",
                    data=f,
                    file_name="bhulekh_output.csv",
                    mime="text/csv"
                )

        except Exception as e:
            st.error(f"❌ Batch failed: {e}")

        finally:
            if uploaded_file:
                os.unlink(input_csv_path)

# import sys
# import tempfile
# import os
# import pandas as pd
# from PyQt5.QtWidgets import (
#     QApplication, QWidget, QLabel, QPushButton, QComboBox,
#     QLineEdit, QVBoxLayout, QHBoxLayout, QFileDialog,
#     QProgressBar, QRadioButton, QGroupBox, QTableWidget,
#     QTableWidgetItem, QMessageBox
# )
# from PyQt5.QtCore import Qt

# from main import run_bhulekh_pipeline, main


# DISTRICT_MAP = {"Chandrapur": "13"}
# TALUKA_MAP = {"Pombhurna": "10"}
# VILLAGE_MAP = {
#     "Dongarhaldi 1": "271300100164010000",
#     "Dongarhaldi2": "271300100164040000",
#     "Dongarhaldi 3": "271300100164720000"
# }


# class BhulekhApp(QWidget):
#     def __init__(self):
#         super().__init__()
#         self.setWindowTitle("Time is Money - Data Extractor")
#         self.setGeometry(200, 200, 800, 600)

#         self.init_ui()

#     def init_ui(self):
#         layout = QVBoxLayout()

#         # -------- Mode Selection --------
#         self.single_radio = QRadioButton("Single Record")
#         self.batch_radio = QRadioButton("CSV Batch")
#         self.single_radio.setChecked(True)

#         mode_layout = QHBoxLayout()
#         mode_layout.addWidget(self.single_radio)
#         mode_layout.addWidget(self.batch_radio)

#         layout.addLayout(mode_layout)

#         # -------- Single Mode --------
#         self.single_group = QGroupBox("Single Record Mode")
#         sg_layout = QVBoxLayout()

#         self.district = QComboBox()
#         self.district.addItems(DISTRICT_MAP.keys())

#         self.taluka = QComboBox()
#         self.taluka.addItems(TALUKA_MAP.keys())

#         self.village = QComboBox()
#         self.village.addItems(VILLAGE_MAP.keys())

#         self.survey_no = QLineEdit("6")

#         self.fetch_btn = QPushButton("Fetch Record")
#         self.fetch_btn.clicked.connect(self.fetch_single)

#         sg_layout.addWidget(QLabel("District"))
#         sg_layout.addWidget(self.district)
#         sg_layout.addWidget(QLabel("Taluka"))
#         sg_layout.addWidget(self.taluka)
#         sg_layout.addWidget(QLabel("Village"))
#         sg_layout.addWidget(self.village)
#         sg_layout.addWidget(QLabel("Survey No"))
#         sg_layout.addWidget(self.survey_no)
#         sg_layout.addWidget(self.fetch_btn)

#         self.single_group.setLayout(sg_layout)
#         layout.addWidget(self.single_group)

#         # -------- Batch Mode --------
#         self.batch_group = QGroupBox("CSV Batch Mode")
#         bg_layout = QVBoxLayout()

#         self.upload_btn = QPushButton("Upload CSV")
#         self.upload_btn.clicked.connect(self.upload_csv)

#         self.run_batch_btn = QPushButton("Run Batch")
#         self.run_batch_btn.clicked.connect(self.run_batch)

#         bg_layout.addWidget(self.upload_btn)
#         bg_layout.addWidget(self.run_batch_btn)
#         self.batch_group.setLayout(bg_layout)
#         self.batch_group.setDisabled(True)

#         layout.addWidget(self.batch_group)

#         # -------- Progress --------
#         self.progress = QProgressBar()
#         layout.addWidget(self.progress)

#         # -------- Table --------
#         self.table = QTableWidget()
#         layout.addWidget(self.table)

#         self.setLayout(layout)

#         self.single_radio.toggled.connect(self.toggle_mode)

#     # -------------------------------
#     def toggle_mode(self):
#         self.single_group.setEnabled(self.single_radio.isChecked())
#         self.batch_group.setEnabled(self.batch_radio.isChecked())

#     # -------------------------------
#     def fetch_single(self):
#         try:
#             self.progress.setValue(10)

#             result = run_bhulekh_pipeline(
#                 district_value=self.district.currentText(),
#                 taluka_value=self.taluka.currentText(),
#                 village_value=self.village.currentText(),
#                 survey_no=self.survey_no.text()
#             )

#             if "error" in result:
#                 QMessageBox.critical(self, "Error", result["error"])
#                 return

#             rows = []
#             for n in result.get("normal_names", []):
#                 rows.append(("Normal", n))
#             for n in result.get("crossed_names", []):
#                 rows.append(("Crossed", n))

#             self.table.setRowCount(len(rows))
#             self.table.setColumnCount(2)
#             self.table.setHorizontalHeaderLabels(["Type", "Name"])

#             for i, (t, n) in enumerate(rows):
#                 self.table.setItem(i, 0, QTableWidgetItem(t))
#                 self.table.setItem(i, 1, QTableWidgetItem(n))

#             self.progress.setValue(100)

#         except Exception as e:
#             QMessageBox.critical(self, "Error", str(e))

#     # -------------------------------
#     def upload_csv(self):
#         path, _ = QFileDialog.getOpenFileName(self, "Select CSV", "", "CSV Files (*.csv)")
#         if path:
#             self.csv_path = path
#             QMessageBox.information(self, "File Selected", path)

#     # -------------------------------
#     def batch_progress_callback(self, srno, done, total):
#         percent = int((done / total) * 100)
#         self.progress.setValue(percent)

#     # -------------------------------
#     def run_batch(self):
#         try:
#             with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as tmp:
#                 tmp.write(open(self.csv_path, "rb").read())
#                 input_csv = tmp.name

#             output_csv = main(input_csv, progress_cb=self.batch_progress_callback)

#             QMessageBox.information(self, "Done", f"Output saved:\n{output_csv}")

#         except Exception as e:
#             QMessageBox.critical(self, "Batch Failed", str(e))


# # -------------------------------
# if __name__ == "__main__":
#     app = QApplication(sys.argv)
#     window = BhulekhApp()
#     window.show()
#     sys.exit(app.exec_())
