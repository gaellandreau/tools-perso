"""Génère Icon.ico : un « D » blanc sur pastille bleue arrondie.

La lettre est rendue depuis Archivo Black (Google Fonts, licence SIL Open
Font), donc entièrement libre de redistribution — contrairement à un glyphe
récupéré sur une banque d'icônes, dont la licence gratuite impose souvent
attribution et restrictions.

La pastille n'est pas décorative : un glyphe sombre sur fond transparent
devient invisible sur une barre des tâches ou un bureau sombre.

Usage : python make_icon.py
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

TAILLE = 512
RAYON = int(TAILLE * 0.22)
BLEU = (31, 106, 165, 255)      # bleu CustomTkinter, assorti à l'interface
LETTRE = "D"

# Polices libres cherchées dans l'ordre. Ajoutez la vôtre si besoin.
POLICES = [
    "ArchivoBlack-Regular.ttf",
    "Archivo-ExtraBold.ttf",
    "Montserrat-Black.ttf",
    "Poppins-Black.ttf",
]


def trouver_police():
    """Cherche une police libre dans les emplacements Windows habituels."""
    dossiers = [
        os.path.join(os.environ.get("LOCALAPPDATA", ""),
                     "Microsoft", "Windows", "Fonts"),
        os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
        os.path.dirname(os.path.abspath(__file__)),
    ]
    for dossier in dossiers:
        for nom in POLICES:
            chemin = os.path.join(dossier, nom)
            if os.path.isfile(chemin):
                return chemin
    return None


def main():
    police = trouver_police()
    if not police:
        print("Aucune police libre trouvée. Installez Archivo Black "
              "(fonts.google.com/specimen/Archivo+Black) ou posez le .ttf "
              "à côté de ce script.", file=sys.stderr)
        return 1

    print(f"police utilisée : {police}")

    toile = Image.new("RGBA", (TAILLE, TAILLE), (0, 0, 0, 0))
    dessin = ImageDraw.Draw(toile)
    dessin.rounded_rectangle([0, 0, TAILLE - 1, TAILLE - 1], radius=RAYON, fill=BLEU)

    # Corps de police ajusté pour que la lettre occupe ~58 % de la pastille.
    cible = int(TAILLE * 0.58)
    corps = cible
    for _ in range(40):
        fonte = ImageFont.truetype(police, corps)
        gauche, haut, droite, bas = dessin.textbbox((0, 0), LETTRE, font=fonte)
        hauteur = bas - haut
        if hauteur >= cible:
            break
        corps += 8

    fonte = ImageFont.truetype(police, corps)
    gauche, haut, droite, bas = dessin.textbbox((0, 0), LETTRE, font=fonte)
    # textbbox donne les marges réelles du glyphe : on centre dessus, et non
    # sur la boîte nominale, sinon la lettre paraît décalée vers le bas.
    x = (TAILLE - (droite - gauche)) // 2 - gauche
    y = (TAILLE - (bas - haut)) // 2 - haut
    dessin.text((x, y), LETTRE, font=fonte, fill=(255, 255, 255, 255))

    ici = os.path.dirname(os.path.abspath(__file__))
    toile.save(os.path.join(ici, "Icon.ico"),
               sizes=[(16, 16), (24, 24), (32, 32), (48, 48),
                      (64, 64), (128, 128), (256, 256)])
    toile.resize((128, 128), Image.LANCZOS).save(os.path.join(ici, "icon_preview.png"))
    print("Icon.ico et icon_preview.png écrits")
    return 0


if __name__ == "__main__":
    sys.exit(main())
