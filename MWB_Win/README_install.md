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

## Dépannage

### Chemins trop longs : `No such file or directory` pendant l'analyse

Par défaut, Windows refuse les chemins de plus de 260 caractères environ. Les résultats étant rangés dans plusieurs sous-dossiers, une analyse peut s'arrêter vers la fin avec une erreur `[Errno 2] No such file or directory` suivie d'un chemin très long.

**Solution 1 : autoriser les chemins longs (droits administrateur nécessaires)**

1. Ouvrir PowerShell et lancer cette commande, puis accepter la demande d'autorisation :

   ```powershell
   Start-Process powershell -Verb RunAs -ArgumentList 'New-ItemProperty -Path HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem -Name LongPathsEnabled -Value 1 -PropertyType DWord -Force'
   ```

2. Redémarrer l'ordinateur, puis relancer l'analyse.

Ce réglage s'applique à tout l'ordinateur. Pour l'annuler, relancer la commande avec `-Value 0`. Certains logiciels, dont Excel, peuvent malgré tout refuser d'ouvrir un fichier dont le chemin est très long : le copier d'abord dans un dossier au chemin plus court.

**Solution 2 : raccourcir le chemin (sans droits administrateur)**

1. Fermer l'application et déplacer le dossier `MWB_Win` vers un emplacement court, par exemple `C:\MWB`.
2. Relancer `install_and_run_windows.bat` depuis ce nouvel emplacement.

Donner aussi un nom court au corpus. Si le chemin reste trop long, utiliser la solution 1.
