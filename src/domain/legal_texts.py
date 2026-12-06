"""Textes juridiques du contrat et des quittances.

Les {{NOM}} sont des emplacements remplis au rendu avec les valeurs du bail (convention choisie par le
bailleur, indépendante de l'outil de rendu). Le choix de la clause applicable est dans clauses.py.
"""

bail_etudiant_titre = "Bail Etudiant"
bail_etudiant_duree = "Le contrat est un bail étudiant d’une durée de 9 mois. \
Les contrats de locations meublées consenties à un étudiant \
ne sont pas reconduits tacitement à leur terme et le locataire peut quitter le logement de \
manière anticipée à n’importe quel moment du bail mais doit respecter un délai de préavis d'\
un mois. Le bailleur peut, quant à lui, mettre fin au bail à son échéance et après avoir donné \
congé."
bail_meuble_duree="Le présent bail de location pour un logement meublé est consenti pour une durée de 1 an. \
À l’issue de cette période, le bail sera reconduit tacitement pour une durée identique, sauf si \
l’une des parties notifie son intention de ne pas renouveler le bail en respectant un préavis \
de trois mois pour le bailleur et d’un mois pour le locataire. \
Le congé devra être signifié par lettre recommandée avec accusé de réception, par acte \
d’huissier ou par remise en main propre contre récépissé ou émargement, en précisant le \
motif du congé le cas échéant."

la_caution_physique = "Désigné ci-après la caution solidaire et indivisible des obligations du Preneur : \n \
\n \
{{NOM_GARANT}} né à {{LIEU_NAISSANCE_GARANT}} le {{DATE_NAISSANCE_GARANT}} et  domicilié {{ADRESSE_GARANT}} se déclare solidairement et indivisiblement de toutes les obligations du Preneur dans le cadre du présent bail."

cautionnement_physique = "Il est expressément convenu entre les parties que le paiement du loyer, des charges, et de toutes autres obligations du locataire résultant du présent bail est garanti par {{NOM_GARANT}}, demeurant à {{ADRESSE_GARANT}}, qui a signé un acte de cautionnement solidaire."

cautionnement_visale = "Le Bailleur a signé un contrat de cautionnement visale avec Action Logement Services. Le contrat de cautionnement visale est joint en annexe de bail. En cas de défaut de paiement de la part du locataire, le bailleur pourra faire appel à cette garantie conformément aux conditions prévues par le dispositif décrit dans le contrat de cautionnement annexé."

# Mention que la caution recopie elle-même avant de signer l'acte (art. 2297 C. civ., art. 22-1 loi 89-462) :
# deux phrases, coupées en lignes à une virgule ou à un « et », une ligne par champ de saisie. Al. 1 :
# engagement de payer ce que doit le locataire en cas de défaillance, plafond en principal et accessoires, en
# chiffres et en lettres, durée. Al. 2 : une caution solidaire reconnaît ne pouvoir exiger que le bailleur
# poursuive d'abord le locataire ou divise ses poursuites entre les cautions, sinon elle garde ces bénéfices.
# Champs {nom} remplis par le domaine (clauses.py) : le même texte est imprimé dans l'acte et vérifié par le
# service de signature.
mention_caution = (
    "Je me porte caution solidaire de {locataire}",
    "et m'engage à payer au bailleur ce que lui doit le locataire en cas de défaillance de celui-ci,",
    "dans la limite de la somme de {plafond_chiffres} euros, principal et accessoires compris,",
    "soit en toutes lettres : {plafond_lettres},",
    "et pour une durée de {duree}.",
    "Je renonce aux bénéfices de discussion et de division",
    "et reconnais ne pouvoir exiger du bailleur qu'il poursuive d'abord le locataire",
    "ou qu'il divise ses poursuites entre les cautions.",
)

signature_des_garants = "Signature du garant :"  # suivi de {{NOM_GARANT}} dans le modèle

doc_visale = "F - Le Contrat de cautionnement visale" 

paragraphe_detail_du_reglement_quittance_premier_mois = "Avec arrivée le {{JOUR_ARRIVEE}} du mois : \n \
Prorata au nombre de jours : \n \
 ({{NOMBRE_JOURS_PREMIER_MOIS}} / {{NOMBRE_JOUR_MOIS}} * {{MONTANT_TOTAL}}), soit {{PRORATA_TOTAL_CC}} euros par mois \n \
\n \
- Part Loyer  = {{PRORATA_LOYER}} euros \n \
- Part Charges = {{PRORATA_CHARGES}} euros"

paragraphe_detail_du_reglement_quittance_dernier_mois = "Avec départ le {{JOUR_DEPART}} du mois : \n \
Prorata au nombre de jours : \n \
 ({{JOUR_DEPART}} / {{NOMBRE_JOUR_MOIS}} * {{MONTANT_TOTAL}}), soit {{PRORATA_TOTAL_CC_DEPART}} euros par mois \n \
\n \
- Part Loyer  = {{PRORATA_LOYER_DEPART}} euros \n \
- Part Charges = {{PRORATA_CHARGES_DEPART}} euros"

titre_detail_du_reglement_quittance = "DETAIL DU REGLEMENT"

