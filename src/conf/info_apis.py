ID_TEMPLATE_BAIL_MEUBLE = '18VYMLwkmgNauvdPfBq6tmbxvBOq0FsPXmTxav1smXAw'

CAUTION_ID = '1mtoeS2JrLf9eW6d4sfJZyEKXzPYIrNn6PcChAcgfmqI'
TEMPLATE_QUITTANCE_ID = '17c2DoLapYklazzCzpsu-UzRQmNmg12Xf1hvi_2jF7AA'
TEMPLATE_ATTESTATION_RECE_CAUTION_ID = '1fP0utOltc96wmZga6IpAaj6DU4Tj3YaPKc6l9xB3Kq4'

ID_REPO_BAUX = '1ZvvwxfDETtw2g34HndCxYnDKO8jr_DYL'

DATABASE_IDS = {
   
     "bien": "a2cc6287e18d475589b27099f09249a0",
    "locataire": "753e298c09d7439e95af9547aeda6532",
     "chambres": "1d87115fd83d4df6a54376c7c2c8d495",
     "garants": "a3f2eaf45ee34d2bbf58922af689e941",
     "loyer": "19bcaf23b1018030a297f00bc3e7670f"
}

QUITTANCE_RESULT_IDS = {
     "QuittanceSuccess" : "124546fa-5451-4b30-b1ac-5122f7740d6e",
     "QuittanceFailure" : "8958d57d-eac7-471d-b1bc-51e9f12e45c3",
     
}

MAP_PAGE_NOTION_BIEN_TO_REPO = {
    # Bien n°1 (page Notion du bien → dossier Drive)
    "1c6caf23-b101-8013-8e7b-eb438aaec8a0" : "1TfnDE5yuk0UB6XFY_1w_wn4SPdXKbdjA",
    # Bien n°2
    "c5c56897-4830-4c20-9838-6fb21fe495b0": "1ihUUCbQsHyW7iWsFxXnIFV-7vL__70Du"
}

# Annexes jointes au bail à la signature : diagnostics du bien, puis notice d'information (PDF Drive).
# Nouveau diagnostic : « Gérer les versions » dans Drive, l'ID ne change pas.
NOTICE_INFORMATION_ID = '10yoiba8eVcNO6N8gBcOV36lUB2p4w7SN'

MAP_PAGE_NOTION_BIEN_TO_ANNEXES = {
    # Bien n°1
    "1c6caf23-b101-8013-8e7b-eb438aaec8a0": ['1EQ7mPwRIPrWKgBAhr-ibn4QfSOO1Os52', NOTICE_INFORMATION_ID],
    # Bien n°2
    "c5c56897-4830-4c20-9838-6fb21fe495b0": ['10tM-6t02TDrHJDWpWuMWXcPcjVFT-Cmf', NOTICE_INFORMATION_ID],
}
