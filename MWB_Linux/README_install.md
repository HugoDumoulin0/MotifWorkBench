# Guide d'installation Linux

## Version simple

1. Récupérer le dossier `MWB_Linux` du Github
2. Ouvrir le dossier et lancer `install_and_run_linux.sh`
4. Suivre les instructions et l'application s'ouvrira pour vous.
5. Après la première installation, vous pouvez lancer directement l'outil avec `launch_motifworkbench.sh`

## Alternative

1. Installer Python
2. Installer R
3. Installer Perl
4. Récupérer le dossier `MWB_Linux` du Github
5. Créer un environnement virtuel
6. Installer les dépendances (pip install -r "src/requirements.txt") [vous installe obligatoirement Torch CPU]
7. Lancer dans le terminal (après avoir activé votre environnement virtuel) : `python run_gui.py`
8. Vous pouvez maintenant utiliser l'outil !

## Mise à niveau

Après remplacement du code, relancer `install_and_run_linux.sh` pour mettre les dépendances à jour. Le lancement conserve l'environnement `.venv`, la détection des outils locaux et les solutions de repli Docker.

Cette version reprend les fonctions macOS : choix ACP/AFC dans Shiny, réutilisation vérifiée des analyses, sélection directe de `metadata.tsv`, navigation dans les résultats précédents et export des archives préparées.

Les anciens profils Linux sont convertis à la lecture. Les anciens résultats restent consultables ; une analyse sans les nouveaux fichiers de cache est recalculée lors de son prochain lancement.
