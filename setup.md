# Environment setup

## Personal Ubuntu VM

The implementation used Ubuntu in VirtualBox with a NAT adapter. The Windows host connected to the Ubuntu VM via SSH to make it easier to paste commands and administer Docker.

Inside Ubuntu, install and start SSH:

```bash
sudo apt update
sudo apt install -y openssh-server openssh-client python3
sudo systemctl enable --now ssh
whoami
sudo ss -ltnp
```

In VirtualBox, open Settings → Network → Adapter 1 → NAT → Port Forwarding. Add the following TCP rule:

| Setting | Value |
| --- | --- |
| Name | SSH |
| Host IP | 127.0.0.1 |
| Host port | 2222 |
| Guest IP | (blank) |
| Guest port | 22 |

From Windows PowerShell, use your own Ubuntu username:

```powershell
Test-NetConnection 127.0.0.1 -Port 2222
ssh -p 2222 UBUNTU_USER@127.0.0.1
```

Check the SSH host key before accepting it. If the connection is refused, verify that the VM is running, SSH is listening on port 22, and the NAT port-forwarding rule is correct. If UFW is active on Ubuntu, use `sudo ufw allow OpenSSH` rather than disabling the firewall.

Install Docker Engine and the Compose plugin using the [official instructions](https://docs.docker.com/engine/install/ubuntu/). Verify:

```bash
sudo docker run --rm hello-world
sudo docker compose version
```

Then follow the repository README. You do not need to install MySQL or Mosquitto separately on Ubuntu: they run inside Docker containers.

## Classroom VM

The classroom server must be reachable over SSH from the personal VM (which may require a school network or VPN). The teacher supplies the hostname or IP address and account credentials. Docker Compose must be installed, and reverse SSH forwarding must be allowed. Do not change server-wide settings without permission.

The classroom publisher runs within the assigned student directory. The transfer script accepts a relative path such as `test/student-name` and refuses to overwrite an existing publisher configuration. Alternatively it creates a uniquely named folder. Each student sharing the classroom VM must use a distinct unused tunnel port. The publisher uses Linux host networking to reach the tunnel's loopback endpoint.

## Troubleshooting

| Problem | Check |
| --- | --- |
| Mosquitto repeatedly restarts | `sudo docker compose logs --tail=30 mosquitto`; check broker config and password-file permissions. |
| Collector cannot connect | Verify the broker is running and wait for `Random-number subscription is active`. |
| Tunnel fails to start | `sudo docker compose logs --tail=30 tunnel`; check SSH key, host fingerprint, remote port availability and forwarding authorization. |
| Publisher cannot connect | Check its logs, the remote loopback listener, tunnel logs and matching MQTT credentials. |
| Compose configuration not found | Run `ls -la` and change to the directory containing the correct `compose.yaml`. |

During implementation, Mosquitto initially restarted with exit code 13. Correcting ownership and permissions of the authentication/config files allowed it to run. The repository's `auth-init` service now includes the config directory/file mode corrections. If needed, from `local/`, repeat the following after confirming a permission error:

```bash
sudo docker compose --profile tools run --rm auth-init
sudo chmod 755 mosquitto/config
sudo chmod 644 mosquitto/config/mosquitto.conf mosquitto/config/acl
sudo chown 1883:1883 mosquitto/config/passwords
sudo chmod 640 mosquitto/config/passwords
sudo docker compose restart mosquitto
```

Never change the generated passwords casually: the database user credentials are initialized on creation of the MySQL data volume.
