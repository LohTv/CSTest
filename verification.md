# Implementation and verification

## Observed results — 11 December 2026

The following results come from the actual classroom deployment and MySQL output recorded during the assignment. The initial local test was explicitly synthetic; the subsequent readings were generated on the remote classroom VM.

| Test | Result |
| --- | --- |
| Windows SSH connection to personal Ubuntu VM | Passed |
| Mosquitto, collector and MySQL startup | Passed after correcting Mosquitto permissions |
| Local MQTT-to-MySQL self-test | Passed: source `setup-test`, value 42 |
| Reverse tunnel | Passed: classroom loopback listener on port 18830, then verified end to end |
| Classroom publisher | Passed: MQTT connection and publication of value 89 observed |
| End-to-end storage | Passed: classroom values 89, 33 and 73 observed in MySQL |
| Sampling interval | Passed: two consecutive intervals of 120 whole seconds |

Local self-test (UTC):

| Source | Value | Measured at | Received at |
| --- | ---: | --- | --- |
| setup-test | 42 | 2026-12-11 07:40:23.611917 | 2026-12-11 07:40:23.672918 |

Classroom end-to-end results (UTC):

```text
random_value  measured_at                 interval_seconds
89            2026-12-11 07:49:21.096885  NULL
33            2026-12-11 07:51:21.207014  120
73            2026-12-11 07:53:21.591138  120
```

The measured intervals before rounding down to whole seconds are 120.110129 s and 120.384124 s. This meets the intended approximate two-minute interval during normal operation. The first interval is NULL because there is no preceding record. The original task's sensor was replaced with random values because of the classroom VM's technical limitations.

## Additional checks to perform

These are recommended reliability tests, not claimed completed results:

1. Query and record the number of classroom rows. Restart the personal stack using `sudo docker compose --profile remote down` followed by `sudo docker compose --profile remote up -d` from `local/` (without `-v`). Check that the earlier rows remain and that new rows arrive.
2. Test temporary tunnel loss and reconnection on your own stack, without disrupting any other student's services. Check that the publisher resumes and note the gaps; readings are not backfilled.
3. Run `python3 -m unittest discover -s tests -v` to test the collector's message validation without running Docker.

The repository is based on the working source and includes small follow-up improvements to the authentication initialization and publisher transfer script. These follow-up changes have not been independently deployed on the actual VMs. The original core publisher, collector and database schema are unchanged.
