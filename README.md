# tutor_mvp
An AI tutor that teaches instead of tells
## DB setup
The following will delete and reinitialize the db as needed
### Step 0: Build & Start Container
Downloads the image, maps internal port configurations (`27017`), and boots up the database container layer in the background.
```bash
bash db_setup.sh 0
```

### Step 2: Provision Virtual Environment
Generates an isolated `.venv` python processing sandbox to keep your system variables clean. skip this if you are using a global one for this repo so you do not double dip installation
```bash
bash db_setup.sh 2
```

### Step 3: Ingest Project Dependencies
install requirements if not done already
```bash
bash db_setup.sh 3
```

### Step 4: Execute Database Creation & Seeding
drops, reinitializes and reseeds the db
```bash
bash db_setup.sh 4
```

### Step 5: Audit Current Cluster
Runs validation probes to query database handles, count active collection objects, and display raw sample data frames.
```bash
bash db_setup.sh 5
```

---

## restarting the db after initial setup

### Step 1: Sequential Warm Boot
Launches your background infrastructure containers without rebuilding existing data layers.
```bash
bash db_setup.sh 1
```

### Step 666: Structural Environment Teardown
Stops active services and completely destroys your local persistent disk volume allocation sandbox. **Warning: This completely deletes your database contents.**
```bash
bash db_setup.sh 666
```