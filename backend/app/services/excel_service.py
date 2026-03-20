import pandas as pd
from datetime import datetime
import os

def export_to_excel(df):
    """
    Exports a pandas DataFrame to an Excel file in the 'exports' directory.
    Returns the basename of the created file.
    """
    export_dir = "exports"
    if not os.path.exists(export_dir):
        os.makedirs(export_dir)

    filename = f"chatbot_output_{datetime.now().timestamp()}.xlsx"
    file_path = os.path.join(export_dir, filename)

    df.to_excel(file_path, index=False)

    return filename
