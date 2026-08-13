import os

from pathlib import Path
from shutil import copy2
from datetime import datetime

from openpyxl import (
    load_workbook,
)

from app.db import (
    get_reports,
)


def export_excel():

    source = Path(
        os.getenv(
            "SOURCE_EXCEL"
        )
    )

    output = Path(
        os.getenv(
            "OUTPUT_EXCEL"
        )
    )

    confidence_threshold = float(
        os.getenv(
            "MIN_CONFIDENCE",
            "0.75",
        )
    )

    output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    copy2(
        source,
        output,
    )

    workbook = load_workbook(
        output
    )

    needs = workbook[
        "Necesidades"
    ]

    offers = workbook[
        "Ofertas"
    ]

    if "Revisión" in workbook.sheetnames:

        review = workbook[
            "Revisión"
        ]

        review.delete_rows(
            1,
            review.max_row,
        )

    else:

        review = (
            workbook.create_sheet(
                "Revisión"
            )
        )

    review.append(
        [
            "ID",
            "Tipo",
            "Confianza",
            "Remitente",
            "Asunto",
            "Municipio",
            "Descripción",
        ]
    )

    reports = get_reports()

    for row in reports:

        confidence = (
            row["confidence"]
            or 0
        )

        report_type = (
            row["report_type"]
        )

        if (
            report_type
            == "IRRELEVANT"
            or confidence
            < confidence_threshold
        ):

            review.append(
                [
                    row["id"],
                    report_type,
                    confidence,
                    row["sender"],
                    row["subject"],
                    row["municipality"],
                    row["description"],
                ]
            )

            continue

        if (
            report_type
            == "NEED"
        ):

            needs.append(
                [
                    row["sender"],
                    row["department"],
                    row["municipality"],
                    row["address"],
                    row["contact"],
                    row["category"],
                    row["description"],
                    row["urgency"],
                    row["observations"],
                    datetime.now(),
                ]
            )

        elif (
            report_type
            == "OFFER"
        ):

            offers.append(
                [
                    row["sender"],
                    row["department"],
                    row["municipality"],
                    row["organization"],
                    row["address"],
                    row["contact"],
                    row["category"],
                    row["description"],
                    None,
                    None,
                    row["availability"],
                    row["observations"],
                    datetime.now(),
                ]
            )

    workbook.save(
        output
    )

    return output