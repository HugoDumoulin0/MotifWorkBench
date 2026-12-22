# Guide d'installation Windows

## Version simple

1. Récupérer le dossier `MWB_Win` du Github
2. Ouvrir le dossier et lancer `install_and_run_windows.bat`
3. Suivre les instructions et l'application s'ouvrira pour vous.
4. Après la première installation, vous pouvez lancer directement l'outil avec `launch_windows.bat`

## Alternative

1. Installer Python 3.12 (version requise)
2. Installer R
3. Installer Strawberry Perl
4. Récupérer le dossier `MWB_Win` du Github
5. Créer un environnement virtuel
6. Installer les dépendances (pip install -r "requirements.txt") [vous installe obligatoirement Torch CPU]
7. Lancer dans le terminal (après avoir activé votre environnement virtuel) : `python run_gui.py`
8. Vous pouvez maintenant utiliser l'outil !

## Mise à niveau

Après remplacement du code, relancer `install_and_run_windows.bat` pour mettre les dépendances à jour. L'installation conserve le choix de PyTorch CPU/CUDA et les exécutables natifs dans `bin_win`.

Cette version reprend les fonctions macOS : choix ACP/AFC dans Shiny, réutilisation vérifiée des analyses, sélection directe de `metadata.tsv`, navigation dans les résultats précédents et export des archives préparées.

Les anciens profils Windows sont convertis à la lecture. Les anciens résultats restent consultables ; une analyse sans les nouveaux fichiers de cache est recalculée lors de son prochain lancement.
