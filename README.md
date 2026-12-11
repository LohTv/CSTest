# CSTest

# Containerized Random-Number Data Collection System

## 1. Project overview

The purpose of this project is to design and implement a distributed data collection system using Docker Compose. A remote classroom virtual machine generates a random integer between 1 and 100 approximately every two minutes (120 seconds). The number is transmitted using MQTT to a Mosquitto broker on a personal Ubuntu virtual machine, processed by a Python collector and stored in a MySQL database.

The original task was to collect CPU temperature. Because the classroom VM could not provide a usable CPU temperature measurement, the data source was replaced with a random-number generator. The rest of the collection architecture remained unchanged.

### System architecture

```mermaid
flowchart TD
  subgraph Classroom[Classroom Linux VM]
    P[Python publisher: 1–100 every 120 s]
    R[127.0.0.1:18830]
    P -->|MQTT QoS 1| R
  end
  subgraph Local[Personal Ubuntu VM in VirtualBox]
    T[Reverse SSH tunnel]
    M[Mosquitto MQTT broker: 1883]
    C[Python collector]
    D[(MySQL database)]
    V[(Persistent Docker volume)]
    T --> M
    M -->|MQTT subscription| C
    C -->|SQL insert| D
    D --- V
  end
  R -->|Encrypted SSH connection| T
```

The personal VM initiates the reverse SSH tunnel to the classroom VM. The publisher connects to the classroom VM's own loopback port (18830 by default), which is forwarded to the personal VM's MQTT broker. This arrangement works with VirtualBox NAT when the classroom SSH server is reachable and allows remote forwarding. Neither the MQTT broker nor MySQL needs a publicly exposed port. The Windows-to-Ubuntu SSH connection used for administration is separate from the data path.

### Repository files

| Path | Purpose |
| --- | --- |
| `local/compose.yaml` | Defines Mosquitto, MySQL, collector, authentication initializer and SSH tunnel. |
| `local/mosquitto/config/mosquitto.conf` | MQTT listener, authentication and persistence settings. |
| `local/mosquitto/config/acl` | MQTT topic access permissions. |
| `local/mysql/init.sql` | Creates the database table and constraints. |
| `local/collector/collector.py` | Subscribes to MQTT, validates data and stores it in MySQL; includes a self-test. |
| `local/collector/Dockerfile`, `requirements.txt` | Collector container build and Python dependencies. |
| `local/tunnel/Dockerfile` | Builds the OpenSSH client container. |
| `local/setup-tunnel.sh` | Creates a dedicated SSH key and configures authorized access. |
| `classroom/compose.yaml` | Defines the remote publisher service. |
| `classroom/publisher.py` | Generates random numbers and publishes them every 120 seconds. |
| `classroom/Dockerfile`, `requirements.txt` | Publisher container build and Python dependencies. |
| `prepare.py` | Generates private `.env` configuration files for both machines. |
| `transfer-classroom.sh` | Transfers only the publisher files to the assigned classroom directory. |
| `.gitignore`, `.dockerignore` files | Exclude generated credentials and unnecessary files. |
| `docs/`, `tests/` | Supporting setup notes, observed test results and automated validation tests. |

## 2. Prerequisites

| Requirement | Purpose |
| --- | --- |
| A host computer and VirtualBox | Run the personal virtual machine. Windows was used in this implementation. |
| Ubuntu Linux (64-bit) | Personal VM operating system; use a release supported by Docker, e.g. Ubuntu 24.04 LTS. |
| Docker Engine and Docker Compose (`docker compose`) | Build and manage containers on both Linux VMs. |
| Python 3, Git, Bash and OpenSSH client | Configure the project, retrieve files and connect to the classroom VM. |
| OpenSSH server on the personal VM (optional) | Administer the personal VM from Windows PowerShell. |
| Authorized classroom Linux VM with Docker Compose | Run the publisher; obtain its IP/hostname, SSH username, port and password from the teacher. |
| Network access | Download images/dependencies and reach the classroom SSH server (school network or VPN if needed). |
| A unique unused classroom TCP port, 1024–65535 | Reverse tunnel endpoint; this project uses 18830 unless another port is assigned. |

The classroom SSH server must allow public-key authentication and reverse TCP forwarding. The teacher must authorize adding a dedicated public key and running the publisher. On a shared classroom VM, use only your assigned directory and tunnel port. Do not change global SSH or Docker settings without permission.

Python packages inside the containers are installed automatically from the supplied requirements files. The collector uses Paho MQTT and MySQL Connector/Python; the publisher uses Paho MQTT and Python's built-in `random` module. MySQL and Mosquitto do not need to be installed separately on Ubuntu.

## 3. Virtual machine setup

### 3.1 Create and prepare the personal VM

Create a Linux/Ubuntu VM in VirtualBox and install Ubuntu. A suggested configuration is 2 vCPUs, 4 GB RAM and a 25 GB virtual disk. These are recommended starting resources, not strict requirements. Under Settings → Network, enable Adapter 1, select NAT and ensure the virtual cable is connected.

Inside Ubuntu, open the terminal and run:

```bash
sudo apt update
sudo apt install -y ca-certificates curl git python3 openssh-client openssh-server unzip
sudo systemctl enable --now ssh
whoami
sudo systemctl status ssh
```

Press `q` to exit the service-status screen. Note the username returned by `whoami`.

### 3.2 Optional: administer Ubuntu through Windows PowerShell

In VirtualBox, open Settings → Network → Adapter 1 → NAT → Advanced → Port Forwarding (shut down the VM first if these settings cannot be edited). Add the rule:

| Setting | Value |
| --- | --- |
| Name | SSH |
| Protocol | TCP |
| Host IP | `127.0.0.1` |
| Host port | `2222` |
| Guest IP | Leave blank |
| Guest port | `22` |

Start the VM. From Windows PowerShell, replacing `UBUNTU_USER` with your own Ubuntu username:

```powershell
Test-NetConnection 127.0.0.1 -Port 2222
ssh -p 2222 UBUNTU_USER@127.0.0.1
```

Verify the SSH host key fingerprint before accepting it, then enter your Ubuntu password. Commands typed or pasted into the resulting SSH session execute on Ubuntu, not Windows. All personal-VM commands below may be executed in this session. Port 2222 is for administration only.

### 3.3 Install Docker Engine and Docker Compose on Ubuntu

If `sudo docker compose version` already works and Docker is running, skip installation. On a fresh Ubuntu VM, configure Docker's official package repository and install the Engine and Compose plugin:

```bash
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
. /etc/os-release
sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<APT
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: ${UBUNTU_CODENAME:-$VERSION_CODENAME}
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
APT
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker run --rm hello-world
sudo docker compose version
```

The `hello-world` container should print a successful welcome message. If Docker was installed previously using different packages, consult the [official Docker installation guide](https://docs.docker.com/engine/install/ubuntu/) before changing that installation.

### 3.4 Obtain the repository

On the personal VM, clone the repository. Replace the example URL with the actual GitHub repository URL. If it is private, authenticate to GitHub first or obtain the ZIP from the repository owner.

```bash
cd ~
git clone https://github.com/OWNER/random-number-data-collection.git
cd ~/random-number-data-collection
```

Alternatively, download and extract the source archive, then enter the directory containing `prepare.py`, `local/` and `classroom/`. The remaining instructions assume that this directory is `~/random-number-data-collection`; adjust paths if you used another location.

**For a fresh deployment only:** the local Compose project name is `random-number`. Do not start a second copy alongside an existing deployment with the same project name and ports. This could recreate existing containers or conflict with existing database credentials.

## 4. Docker configuration

### 4.1 Generate the configuration files

Run on the personal VM from the repository root:

```bash
cd ~/random-number-data-collection
python3 prepare.py
```

Enter the following values when prompted:

| Prompt | Value |
| --- | --- |
| Classroom VM IP address or hostname | Provided by the teacher (not the IP of your own VM). |
| Classroom SSH username | Provided by the teacher. |
| Classroom SSH port | Normally 22; use the assigned port if different. |
| Classroom loopback MQTT port | 18830 if available, otherwise a unique assigned port. |

The script creates `local/.env` and `classroom/.env`, generates separate strong database and MQTT passwords and assigns a unique classroom Compose project name. The two MQTT configurations share the generated publisher credential. The classroom SSH password is not stored. Do not regenerate these files for an existing deployment, because the passwords must match the database and broker. Do not commit the files to GitHub.

### 4.2 Understand the Docker Compose services

The local Compose configuration (`local/compose.yaml`) defines these services:

| Service | Image / build | Function |
| --- | --- | --- |
| `mosquitto` | `eclipse-mosquitto:2.0.23` | Authenticated MQTT broker on port 1883, published only on the personal VM's loopback interface. |
| `mysql` | `mysql:8.4` | Stores data in a named volume (`mysql_data`). Port 3306 is internal to Docker. |
| `collector` | Python 3.12-based Dockerfile | Subscribes to the broker and inserts valid data into MySQL. Waits for the database health check. |
| `auth-init` | Mosquitto image, `tools` profile | Creates the broker password file and sets file ownership and permissions; runs once and exits. |
| `tunnel` | Debian-based OpenSSH client, `remote` profile | Automatically establishes and maintains a reverse SSH tunnel. |

Docker Compose creates a default private network for Mosquitto, the collector and MySQL. The collector can access them through their service names (`mosquitto` and `mysql`). The tunnel uses Linux host networking to reach the broker's published loopback port.

The remote Compose configuration (`classroom/compose.yaml`) builds the publisher using its own Dockerfile. It also uses Linux host networking so `127.0.0.1` refers to the classroom machine, where the forwarded MQTT port is listening.

### 4.3 Build and start the local services

Initialize the authentication file **before** starting the broker:

```bash
cd ~/random-number-data-collection/local
sudo docker compose --profile tools run --rm auth-init
sudo docker compose config --quiet
sudo docker compose up -d --build
sudo docker compose ps
sudo docker compose logs --tail=40 collector
```

The first command creates the `mosquitto/config/passwords` file; it is deliberately not included in the repository. `config --quiet` validates the Compose configuration without displaying credentials. Docker downloads the images and builds the Python collector. MySQL should become healthy, and Mosquitto and the collector should show `Up`. The collector should eventually log `Random-number subscription is active`. Do not proceed to the remote setup until the local test in the next sections passes.

## 5. MQTT configuration

### 5.1 Broker and access control

Mosquitto is configured in `local/mosquitto/config/mosquitto.conf`:

```conf
listener 1883 0.0.0.0
allow_anonymous false
password_file /mosquitto/config/passwords
acl_file /mosquitto/config/acl
persistence true
persistence_location /mosquitto/data/
autosave_interval 30
log_dest stdout
connection_messages true
```

The listener accepts connections on the container's network. Docker Compose restricts the host port binding to `127.0.0.1:1883`. Anonymous MQTT access is disabled. Authentication uses the password file created by `auth-init`. The `acl` file permits the publisher to write to `classroom/classroom-vm/random_number` and the collector to read `classroom/+/random_number` and publish its own test messages to `classroom/setup-test/random_number`.

The remote publisher sends a JSON message with MQTT Quality of Service (QoS) 1. For example (illustrative data):

```json
{
  "sample_id": "de0638ee-29f0-47a1-bfb1-c12c4adfa604",
  "source": "classroom-vm",
  "random_value": 73,
  "measured_at": "2026-12-11T09:00:00+00:00"
}
```

Each sample has its own UUID and UTC timestamp. QoS 1 supports at-least-once delivery to the broker; duplicates are handled by the collector and database. It does not by itself guarantee lossless end-to-end storage during all outages.

### 5.2 Test the broker and collector locally

On the personal VM, in `local/`:

```bash
sudo docker compose logs --tail=30 mosquitto
sudo docker compose logs --tail=30 collector
sudo docker compose exec collector python collector.py --self-test
sudo docker compose logs --tail=30 collector
```

Run the test only after the collector reports `Random-number subscription is active`. The self-test publishes the synthetic number 42 to the test topic using the collector's MQTT credentials. The collector should log `Stored setup-test: 42` followed by a sample UUID. Verify that the row is actually stored using the SQL query in Section 6. This is a pipeline test, not a classroom reading.

## 6. Database configuration

### 6.1 Initialization and structure

The MySQL container uses environment variables in `local/compose.yaml` to create the database `random_data` and user `collector`. On the first startup of an empty data volume, the container automatically executes `local/mysql/init.sql` (mounted at `/docker-entrypoint-initdb.d/01-init.sql`). It creates the `random_number` table:

| Field | SQL type | Description |
| --- | --- | --- |
| `sample_id` | `CHAR(36)` | Primary key, a unique sample UUID. |
| `source` | `VARCHAR(64)` | Identifies the source, e.g. `classroom-vm` or `setup-test`. |
| `random_value` | `INT` | Random integer, constrained to 1–100. |
| `measured_at` | `DATETIME(6)` | Measurement timestamp in UTC. |
| `received_at` | `TIMESTAMP(6)` | Database receipt timestamp; defaults to the current time. |
| `mqtt_topic` | `VARCHAR(255)` | Original MQTT topic. |

An index on `(source, measured_at)` supports time-ordered queries by source. The collector validates the received JSON, UUID, source, topic, integer range and timestamp. It uses parameterized SQL, commits before acknowledging valid messages and uses the primary key to prevent duplicate rows for the same sample ID.

The database files are stored in the `mysql_data` named volume. The initialization script and initial credentials are applied only when the data directory is first initialized. Normal container recreation does not remove this volume.

### 6.2 Check the database

On the personal VM, in `local/`, open the MySQL command line using the existing container credentials without displaying the password:

```bash
sudo docker compose exec mysql sh -c 'MYSQL_PWD="$MYSQL_PASSWORD" mysql -u"$MYSQL_USER" "$MYSQL_DATABASE"'
```

At the `mysql>` prompt, run:

```sql
SHOW TABLES;
DESCRIBE random_number;
SELECT source, random_value, measured_at, received_at
FROM random_number
WHERE source = 'setup-test'
ORDER BY received_at DESC;
```

The result should contain the test value 42. Exit MySQL with `exit;` (or Ctrl+D). This does not stop the database. At this point, the local MQTT-to-MySQL pipeline has been verified.

## 7. Remote machine configuration

### 7.1 Verify classroom access and Docker

On the personal VM, use the saved connection settings to log in. Replace the placeholders below with the teacher's actual login details (do not enter passwords in the command):

```bash
ssh -p SSH_PORT CLASSROOM_USER@CLASSROOM_HOST
```

Use the classroom SSH password when prompted, and verify its SSH host fingerprint with the teacher. On the classroom VM:

```bash
hostname
sudo docker compose version
ss -ltn 'sport = :18830'
```

Substitute your configured tunnel port for 18830. Before your tunnel is started, the chosen port should be unused. If another student already uses it, choose an unused port and update `REMOTE_MQTT_PORT` to the same value in both generated `.env` files before creating the tunnel or transferring the publisher. If Docker is not installed or SSH forwarding is prohibited, ask your teacher rather than changing the shared server yourself. Type `exit` to return to the personal VM.

### 7.2 Set up and start the reverse SSH tunnel

With the teacher's permission to install a dedicated public key, run on the personal VM:

```bash
cd ~/random-number-data-collection/local
bash setup-tunnel.sh
sudo docker compose --profile remote up -d --build
sudo docker compose --profile remote ps
sudo docker compose logs --tail=30 tunnel
```

The setup script creates a dedicated Ed25519 SSH key, installs its public key into the authorized classroom account using `ssh-copy-id`, saves the trusted host key and tests unattended login. Enter the classroom password when asked. Verify the host fingerprint before accepting it. The private key remains on the personal VM and is mounted read-only into the tunnel container. The tunnel container establishes this mapping:

```text
Classroom VM 127.0.0.1:18830 -> SSH reverse tunnel -> Personal VM 127.0.0.1:1883
```

The `tunnel` service should stay running. The tunnel may have no logs on success. A listening classroom port alone does not prove that the correct tunnel is working; the end-to-end test in Section 9 confirms it.

### 7.3 Transfer the publisher to the assigned classroom directory

On the personal VM, from the repository root:

```bash
cd ~/random-number-data-collection
bash transfer-classroom.sh test/student-name
```

Replace `test/student-name` with your assigned directory, relative to the classroom account's home directory. In the original implementation, the publisher was placed in `~/test/petrshvab`. Alternatively, if the teacher permits an automatically generated directory, run `bash transfer-classroom.sh` without an argument instead. Run only one transfer command. The script refuses to overwrite an existing publisher configuration.

The transfer includes `compose.yaml`, `Dockerfile`, `requirements.txt`, `publisher.py`, `.dockerignore` and the publisher's generated `.env` file. No database credentials or private SSH key are transferred. The script prints the destination path.

Log into the classroom VM using the SSH command in Section 7.1 and change to your assigned directory. For example:

```bash
cd ~/test/student-name
ls -la
ss -ltn 'sport = :18830'
sudo docker compose config --quiet
```

Use your actual directory and tunnel port. The listener should be bound to `127.0.0.1` on the chosen port. The publisher Compose file sets `MQTT_HOST` to `127.0.0.1`, uses the forwarded port from `.env`, sets `SOURCE_ID` to `classroom-vm` and sets `INTERVAL_SECONDS` to `"120"`. The Python script generates a value using `random.randint(1, 100)`, adds a UUID and timestamp, and publishes the resulting JSON message.

On a classroom server with a shared SSH account, directory permissions cannot protect files from other users of that same account. Use only your assigned folder and project; follow the teacher's access and credential policy.

## 8. System execution

### 8.1 First start and normal operation

Once the configurations above are complete, start the services in the following order:

**Personal VM — broker, database, collector and tunnel:**

```bash
cd ~/random-number-data-collection/local
sudo docker compose --profile remote up -d --build
sudo docker compose --profile remote ps
sudo docker compose logs --tail=30 collector
sudo docker compose logs --tail=30 tunnel
```

On later starts, `--build` is not necessary unless source files or Dockerfiles have changed. The `auth-init` service only needs to run when creating or deliberately repairing the password file. Do not rerun `prepare.py` for an existing installation.

**Classroom VM — publisher:**

```bash
cd ~/test/student-name
sudo docker compose up -d --build
sudo docker compose ps
sudo docker compose logs -f publisher
```

Replace the directory with your actual assigned publisher directory. The publisher should log `Connected to MQTT; generating integers from 1 to 100`, followed by `Published random number:` and a JSON payload. The first reading is sent immediately after MQTT connection, with subsequent readings approximately every 120 seconds during normal operation. Press Ctrl+C to stop following logs; the detached publisher container continues running.

The Windows PowerShell sessions can be closed after startup. Both Linux VMs must remain running, and the personal VM must maintain network access to the classroom SSH server for continuous collection.

### 8.2 Stop the system safely

Stop the publisher first. On the classroom VM, enter only your own assigned publisher directory:

```bash
cd ~/test/student-name
sudo docker compose down
```

Then, on the personal VM:

```bash
cd ~/random-number-data-collection/local
sudo docker compose --profile remote down
```

Do **not** add `-v` or run volume-pruning commands: they can delete stored measurements. Do not stop or remove other students' containers. To restart, repeat Section 8.1 in the same project directories using the existing configuration files.

### 8.3 Useful operating commands

Run each command from the directory containing the relevant `compose.yaml` file.

| Task | Command |
| --- | --- |
| Check all personal services | `sudo docker compose --profile remote ps` |
| Check the remote publisher | `sudo docker compose ps` (classroom VM) |
| Read recent collector logs | `sudo docker compose logs --tail=30 collector` (personal VM) |
| Follow publisher logs | `sudo docker compose logs -f publisher` (classroom VM) |
| Leave live logs | Ctrl+C |
| Leave MySQL | `exit;` at the `mysql>` prompt |
| Leave an SSH session | `exit` at the Linux shell prompt |

## 9. Verification

### 9.1 Verify that classroom measurements are stored

On the personal VM, in `local/`, open MySQL:

```bash
sudo docker compose exec mysql sh -c 'MYSQL_PWD="$MYSQL_PASSWORD" mysql -u"$MYSQL_USER" "$MYSQL_DATABASE"'
```

Query the classroom readings separately from the synthetic setup test:

```sql
SELECT source, random_value, measured_at, received_at
FROM random_number
WHERE source = 'classroom-vm'
ORDER BY measured_at DESC
LIMIT 10;
```

The result should include the values shown in the classroom publisher logs. Verify that the number of rows increases over successive two-minute intervals:

```sql
SELECT COUNT(*) AS classroom_readings
FROM random_number
WHERE source = 'classroom-vm';
```

### 9.2 Verify the sampling interval

After at least three readings have arrived, execute:

```sql
SELECT random_value, measured_at,
       TIMESTAMPDIFF(SECOND,
           LAG(measured_at) OVER (ORDER BY measured_at),
           measured_at) AS interval_seconds
FROM random_number
WHERE source = 'classroom-vm'
ORDER BY measured_at;
```

Actual results recorded during implementation on 11 December 2026:

| Random value | Measurement time (UTC) | Interval (whole seconds) |
| ---: | --- | ---: |
| 89 | 07:49:21.096885 | NULL |
| 33 | 07:51:21.207014 | 120 |
| 73 | 07:53:21.591138 | 120 |

The initial `NULL` is expected because the first measurement has no predecessor. The actual elapsed times were 120.110129 and 120.384124 seconds. The whole-second SQL result confirms the approximate two-minute sampling cadence. Your reproduced deployment will generate different random values. These rows were observed in the real classroom deployment; they are not inserted by the initialization script.

### 9.3 Additional verification and limitations

The local synthetic test (42) and end-to-end classroom data collection tests passed in the original implementation. Recommended further tests:

- **Persistence:** record the classroom row count, stop both stacks as described in Section 8.2, restart them without deleting volumes, and verify that the earlier rows remain and that new rows arrive.
- **Network recovery:** on your own stack only, temporarily stop and restart the tunnel, then verify that new readings arrive after reconnection. Do not interfere with other students' services.
- **Data validation:** on the personal VM, run from the repository root:

  ```bash
  python3 -m unittest discover -s tests -v
  ```

  The unit tests check valid and invalid message formats, including range, topic and timestamp validation. They do not replace integration tests with Docker, MQTT and MySQL.

The publisher retains at most one pending reading in memory during a network interruption, pauses sampling until transmission resumes, and does not backfill missing intervals. A publisher restart can lose a pending reading. These limitations are acceptable for a basic classroom demonstration but would require durable queuing in a production monitoring system.

See [recorded verification results](docs/verification.md) for additional evidence. The repository is based on the working implementation and includes follow-up fixes to authentication file permissions and transfer into assigned classroom directories. Those packaging changes have not been independently redeployed on the actual VMs.

## 10. Troubleshooting

### 10.1 Windows SSH connection refused

**Symptom:** `ssh: connect to host 127.0.0.1 port 2222: Connection refused`.

Check that the personal VM is running, its network adapter is NAT, and the port-forwarding rule maps Windows port 2222 to Ubuntu port 22. In the Ubuntu terminal:

```bash
sudo systemctl status ssh
sudo ss -ltnp
sudo ufw status
```

If SSH is not running, use `sudo systemctl enable --now ssh`. If UFW is enabled and blocks SSH, allow OpenSSH with `sudo ufw allow OpenSSH`. In Windows, repeat `Test-NetConnection 127.0.0.1 -Port 2222`. Do not disable the entire firewall.

### 10.2 Mosquitto repeatedly restarts (exit code 13)

This happened during the original implementation. Check the broker logs and files from `local/`:

```bash
sudo docker compose logs --tail=30 mosquitto
sudo ls -l mosquitto/config/
```

If the logs indicate that the broker cannot open its configuration, ACL or password file, repair the authentication file and permissions:

```bash
sudo docker compose --profile tools run --rm auth-init
sudo chmod 755 mosquitto/config
sudo chmod 644 mosquitto/config/mosquitto.conf mosquitto/config/acl
sudo chown 1883:1883 mosquitto/config/passwords
sudo chmod 640 mosquitto/config/passwords
sudo docker compose restart mosquitto
sudo docker compose ps
```

The updated `auth-init` service already performs these file permission corrections. This repair uses the existing generated credentials; do not generate new ones. If the logs indicate a different error, troubleshoot that error rather than repeatedly changing permissions.

### 10.3 Compose configuration file not found

**Symptom:** `cat: compose.yaml: No such file or directory`, or Docker Compose reports that no configuration file was provided. This occurred when the assigned classroom directory was initially empty. Use `pwd` and `ls -la` to check your directory. On the personal VM, enter `~/random-number-data-collection/local`. On the classroom VM, transfer the publisher as in Section 7.3 and enter the directory printed by the transfer script. Do not run Compose from the wrong student's directory.

### 10.4 Other common errors

| Symptom | Solution |
| --- | --- |
| Docker command not found / permission denied | Verify Docker installation and use the `sudo docker compose` commands shown in the tutorial. |
| MySQL stays unhealthy | Run `sudo docker compose logs --tail=50 mysql`. Wait for first-time initialization; check the SQL file and existing database credentials. Do not delete the data volume to fix a login problem. |
| Collector cannot connect or subscribe | Check Mosquitto status and logs; ensure authentication initialization succeeded and the generated MQTT credentials match the existing password file. |
| SSH authentication or host-key error | Check the teacher-provided SSH details, the dedicated key, and the trusted host fingerprint. Repeat the key setup only if authorized. |
| `remote port forwarding failed` | Check `sudo docker compose logs --tail=30 tunnel`. Ask the teacher whether forwarding is permitted and the port is free. If a port must change, update `REMOTE_MQTT_PORT` consistently in the local and deployed classroom `.env` files, then recreate the tunnel and publisher with `sudo docker compose --profile remote up -d --force-recreate tunnel` and `sudo docker compose up -d --force-recreate publisher` in their respective directories. |
| Publisher cannot connect to MQTT | On the classroom VM, check the loopback listener with `ss -ltn 'sport = :18830'` (use your port). On the personal VM, check the tunnel and Mosquitto logs. Verify matching publisher credentials. |
| Publisher logs show messages but MySQL has no classroom rows | Check collector logs for subscription, validation or database errors; verify that the publisher's tunnel is connected to your broker. Query `WHERE source = 'classroom-vm'`. |
| The SQL interval is longer than 120 seconds | Check publisher and tunnel logs for interruption or reconnects. Sampling pauses while a pending message cannot be delivered; missing intervals are not backfilled. |
| Credentials accidentally appear in Git | Stop sharing the repository, rotate exposed credentials (including revoking an exposed SSH key with authorization), and remove sensitive material from Git history. `.gitignore` does not remove already tracked files. |

### Security notes

The repository contains source code and configuration templates, not the live `.env` files, broker password hashes, private SSH keys, actual classroom IP address or login password. The `.gitignore` excludes generated secrets. Generate your own credentials and use the assigned port/directory. Do not publish `docker compose config` output or screenshots that expose credentials or private network details. MQTT is protected in transit between the two machines by SSH, and neither the database nor the broker needs a public host port. Keep the GitHub repository private until you have reviewed its contents and know your teacher's sharing requirements.

### References

- [Docker Engine installation on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)
- [Docker Compose startup order](https://docs.docker.com/compose/how-tos/startup-order/)
- [Mosquitto documentation](https://mosquitto.org/documentation/)
- [MySQL official container image](https://hub.docker.com/_/mysql)
- [OpenSSH client manual](https://man.openbsd.org/ssh)
