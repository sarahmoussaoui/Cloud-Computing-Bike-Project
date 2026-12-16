# Projet Cloud Computing

**Échéance** : Le dimanche qui précède l’examen terminal à 00 h 00  
**Dépôt** : [Espace de remise AMU](https://amubox.univ-amu.fr/s/XPWf87aF7KxJf3m)  
**Format** : Archive ZIP du projet.

## Votre mission

Un opérateur de vélos en libre-service veut repérer les stations où il faut intervenir. Votre équipe construit une carte Vélib’ pour répondre à deux questions. Où reste-t-il des vélos ? Quelles stations se retrouvent régulièrement à vide ?

Vous réalisez le **tronc commun**, puis vous approfondissez le projet avec **un parcours métier au choix**.

## Tronc commun · quatre jalons

### 1. Afficher les stations Vélib’ sur une carte

Explorez les flux GBFS de Vélib’ Métropole. Associez la localisation des stations à leur état à l’aide de `station_id`, puis affichez les disponibilités sur une carte.

Vous pouvez utiliser Next.js et ajouter FastAPI si votre architecture le justifie. Déployez l’application finale sur une VM Linux Azure, Oracle Cloud ou AWS.

### 2. Collecter les données chaque minute

Mettez en place une collecte planifiée sur Azure ou AWS. Chaque minute, récupérez l’état de toutes les stations et archivez la réponse brute, avec son horodatage de collecte, dans Blob Storage ou S3. Azure Functions et AWS Lambda sont deux points de départ possibles.

### 3. Transformer et charger les relevés

Chargez les relevés archivés dans une base de données de votre choix. Vous pouvez les transformer avant ou après le chargement. Expliquez votre choix et conservez l’horodatage de collecte et celui fourni par Vélib’.

L’application finale lit les données chargées en base. Sur la carte, affichez le nombre de vélos du dernier relevé et son heure de mise à jour (`last_reported`). Distinguez une station qui peut louer et qui est à zéro vélo, une station fermée à la location et une station dont l’état est inconnu.

### 4. Calculer et afficher les indicateurs

Calculez les deux indicateurs suivants par station et par heure à partir de `station_status.json`.

| Indicateur                            | Calcul                                                                                                            |
|---------------------------------------|-------------------------------------------------------------------------------------------------------------------|
| **Taux de relevés à zéro vélo**       | Nombre de minutes exploitables avec `num_bikes_available = 0`, divisé par le nombre total de minutes exploitables |
| **Nombre moyen de vélos disponibles** | Moyenne de `num_bikes_available` sur les minutes exploitables                                                     |

Rattachez chaque observation à son heure de collecte d’origine, y compris lors d’un rejeu. Comptez au maximum une observation par station et par minute. Une minute est exploitable si le relevé est présent, que le nombre de vélos est renseigné et que la station peut louer (`is_renting = 1`).

Affichez la **couverture** avec les indicateurs, en indiquant le nombre de minutes exploitables sur 60. Si aucune minute n’est exploitable, affichez « données insuffisantes ». Par exemple, avec 12 minutes exploitables dont 3 à zéro vélo, le taux est de 25 % et la couverture de 12/60.

## Parcours métier · un module au choix

Les trois parcours s’appuient sur la même carte et le même historique. Démontrez au moins une étape de votre module sur votre environnement déployé.

| Parcours           | Question de départ                                             | Ce que vous démontrez                                                                                                                                                                                                                                                                                                                                                        |
|--------------------|----------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| **Data Engineer**  | Comment faire une reprise sur erreur ?                         |  Interrompez le traitement qui charge les relevés en base et laissez la collecte tourner jusqu’à ce qu’au moins trois nouveaux fichiers soient archivés. Rétablissez le traitement et laissez-le traiter les fichiers en attente automatiquement, sans redéposer de fichier ni lancer de commande de chargement.                                                             |
| **Data Analyst**   | Quelles stations et quels créneaux méritent une intervention ? | Publiez un tableau de bord et défendez deux recommandations de rééquilibrage avec des calculs reproductibles. Montrez comment une baisse de la couverture affecte vos conclusions. Vous pouvez étudier la récurrence des stations à zéro vélo par créneau ou le taux de relevés sans bornette libre lorsque le retour est autorisé (`is_returning = 1`).                     |
| **Data Scientist** | Peut-on anticiper une station vide cinq minutes à l’avance ?   | Entraînez un modèle simple et publiez ses prédictions via FastAPI. Sur une période postérieure à l’entraînement, comparez le modèle à la règle « l’état actuel persiste ». Utilisez une période de test qui contient des passages à zéro. Justifiez le seuil d’alerte et analysez les fausses alertes et les ruptures manquées, quel que soit le résultat de la comparaison. |

### Piste facultative

**Talk to Data.** Un mini-chat répond aux questions sur les stations à partir de FastAPI et indique l’heure du relevé.

## Ressources et technologies

| Étape         | Ressources                                                                                                                                                                                                                                                                                                                                                   |
|---------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Cloud Azure   | [Azure](https://azure.microsoft.com/fr-fr/) · [Azure for Students](https://azure.microsoft.com/fr-fr/free/students/) · [Portail Azure](https://portal.azure.com/)                                                                                                                                                                                            |
| Docker & Git  | [Installer Docker](https://docs.docker.com/get-docker/) · [Démarrer avec Docker Compose](https://docs.docker.com/compose/gettingstarted/) · [Git](https://git-scm.com/docs)                                                                                                                                                                                  |
| Web App & API | [Next.js](https://nextjs.org/docs) · [Leaflet](https://leafletjs.com/examples/quick-start/) · [Python](https://docs.python.org/fr/3/) · [FastAPI](https://fastapi.tiangolo.com/tutorial/)                                                                                                                                                                    |
| Cloud Service | [Créer une VM Linux Azure](https://learn.microsoft.com/fr-fr/azure/virtual-machines/linux/quick-create-portal) · [Planifier une Azure Function](https://learn.microsoft.com/fr-fr/azure/azure-functions/functions-bindings-timer) · [Utiliser Blob Storage en Python](https://learn.microsoft.com/en-us/azure/storage/blobs/storage-quickstart-blobs-python) |

### Données Vélib’

- **Consulter la documentation.** [Vélib’ Métropole](https://www.velib-metropole.fr/fr/donnees-open-data-gbfs-du-service-velib-metropole) · [Catalogue des flux GBFS](https://velib-metropole-opendata.smovengo.cloud/opendata/Velib_Metropole/gbfs.json).
- **Localiser les stations.** [`station_information.json`](https://velib-metropole-opendata.smovengo.cloud/opendata/Velib_Metropole/station_information.json) fournit leur identifiant, leur nom et leurs coordonnées.
- **Lire les disponibilités.** [`station_status.json`](https://velib-metropole-opendata.smovengo.cloud/opendata/Velib_Metropole/station_status.json) fournit le nombre de vélos et de bornettes disponibles, l’état de la location et du retour, et l’heure de la dernière mise à jour.
- **Vérifier les calculs.** Un jeu de relevés rejouable sera fourni au lancement. Il comprend une station à zéro vélo, une minute manquante et un relevé tardif. Un autre extrait servira à la vérification en soutenance.

**Ressources AWS** : [AWS](https://aws.amazon.com/fr/) · [Offre gratuite AWS](https://aws.amazon.com/fr/free/) · [Console AWS](https://console.aws.amazon.com/) · [Démarrer avec Lambda](https://docs.aws.amazon.com/lambda/) · [Planifier une Lambda avec EventBridge Scheduler](https://docs.aws.amazon.com/lambda/latest/dg/with-eventbridge-scheduler.html) · [Démarrer avec S3](https://docs.aws.amazon.com/AmazonS3/latest/userguide/GetStartedWithS3.html).

# Grille d’évaluation · Projet Vélib’

Remettez une archive ZIP contenant l’ensemble de votre rendu, y compris une vidéo de démonstration de votre projet

| Axe                                  | Critère                                                | Points |
|--------------------------------------|--------------------------------------------------------|-------:|
| **Architecture et choix techniques** | Schéma de l’architecture                               |      2 |
|                                      | Justification des choix techniques                     |      2 |
| **Réalisation technique**            | Pipeline de données, collecte, archivage et chargement |      5 |
|                                      | Application et déploiement                             |      4 |
|                                      | Parcours choisi                                        |      3 |
| **Résultats techniques**             | du tronc commun                                        |      2 |
|                                      | du parcours choisi                                     |      2 |
| **Total**                            |                                                        | **20** |
