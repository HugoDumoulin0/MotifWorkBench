# Vérification des distributions

Les dossiers `MWB_Win` et `MWB_Linux` restent autonomes. Ils partagent les fonctions d'analyse et d'interface de macOS, avec les adaptations suivantes : exécutables Windows et variable `MWB_BIDESPANTREE_BIN`, recherche de R, verrous de fichiers Windows, CUDA, chemins Docker et polices propres à l'OS. Les scripts d'installation et les binaires distribués sont conservés.

Les tests utilisent `unittest`, sans dépendance de test Python supplémentaire. Exécuter avec un Python disposant des dépendances de l'application :

```bash
MWB_TEST_DISTRIBUTION=MWB_Win python -m unittest discover -s tests -v
MWB_TEST_DISTRIBUTION=MWB_Linux python -m unittest discover -s tests -v
python tests/smoke_gui.py MWB_Win
python tests/smoke_gui.py MWB_Linux
```

Dans PowerShell, définir `$env:MWB_TEST_DISTRIBUTION = "MWB_Win"` avant de lancer `python -m unittest discover -s tests -v`.

Les tests complets créent un projet temporaire, produisent les matrices et les spécificités avec les vrais outils, vérifient la réutilisation du cache, exportent puis réimportent une archive, calculent l'ACP/AFC dans les réactifs Shiny et attendent une réponse HTTP du serveur :

```bash
docker build -f MWB_Linux/Dockerfile.cwb -t motifworkbench-cwb MWB_Linux
python tests/smoke_pipeline.py MWB_Linux --docker
python tests/smoke_pipeline.py MWB_Win
```

Docker doit être démarré, l'image `ubuntu:22.04` disponible pour BideSpanTree, R et ses packages installés. `shiny::testServer` utilise aussi le package R `testthat`. Ajouter `--raw` pour tester l'annotation spaCy, avec un modèle français déjà installé. Sans cette option, le test utilise les fichiers CoNLL-U de son corpus d'exemple. Aucun corpus ni résultat utilisateur n'est modifié.

Un test du dossier Windows sur un hôte macOS/Linux vérifie le code commun et simule les mécanismes Windows dans les tests unitaires. Il ne remplace pas un lancement natif de l'application sur Windows, en particulier pour CUDA et les exécutables `.exe`.
