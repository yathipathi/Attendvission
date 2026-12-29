from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from secrets import token_urlsafe

def generate():
    target = Path(__file__).resolve().parents[1] / "web/public/examples"
    target.mkdir(exist_ok=True)
    email = "lecturer@example.test"
    samples = {
        "lecturers": [
            ["name", "email", "password", "employee", "department", "designation", "joined"],
            ["Demo Lecturer", email, token_urlsafe(12), "EMP001", "CSE", "Lecturer", "2026-01-01"],
        ],
        "schedule": [
            ["teacher", "group", "subject", "day", "start", "end", "room"],
            [email, "CSE 4 A", "Computer Networks", "2027-01-04", "09:00", "10:00", "101"],
        ],
        "students": [
            ["roll", "name"],
            ["23CSE00001", "Demo Student One"],
            ["0123456789", "Demo Student Two"],
        ],
    }
    for kind, rows in samples.items():
        book = Workbook()
        sheet = book.active
        sheet.title = kind.title()
        sheet.freeze_panes = "A2"
        sheet.sheet_view.showGridLines = False
        for i,row in enumerate(rows,1):
            sheet.row_dimensions[i].height = 26
            for j,value in enumerate(row,1):
                cell = sheet.cell(i,j,value)
                cell.number_format = "@"
                cell.font = Font(name="Calibri",size=12,bold=i==1,color="FFFFFF" if i==1 else "153545")
                cell.fill = PatternFill("solid",fgColor="10695E" if i==1 else "EAF5F2")
                cell.alignment = Alignment(horizontal="left",indent=1,vertical="center")
                col = sheet.column_dimensions[get_column_letter(j)]
                col.width = max(col.width,len(value)+7,17)
        book.save(target / (kind+".xlsx"))

if __name__ == "__main__":
    generate()
