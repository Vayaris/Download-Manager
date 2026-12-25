# Release validation

Use disposable Linux machines, disposable credentials and generated files. Keep the test destination separate from any library. Record the revision, operating system, free space and service versions.

| Scenario | Check |
| --- | --- |
| Clean setup | Install on an empty VM, create an administrator and transfer a known fixture. Compare SHA-256 with the original. |
| Interrupted transfer | Stop the fixture server midway, restore it and check progress, retry count and the final digest. Repeat with a changed validator. |
| Engine restart | Stop and start only the test engine. Verify one task per source and preservation of manual pauses. |
| Storage outage | Disconnect a disposable mount and confirm that the underlying directory stays empty. Restore it and check recovery. |
| Space pressure | Use a small test volume. A blocked large job should allow eligible jobs to proceed. |
| Throughput | Queue 100 controlled files, cap aria2 at 50 MiB/s and compare bytes over a steady 60-second interval. Record folder latency separately. |
| Upgrade | Use a synthetic v3 database, upgrade and compare account, queue and history counts. Rehearse restoration in a fresh VM. |
| Endurance | Run mixed batches for 24 hours, then 72 hours. Track memory, file descriptors, repeated reconnects and duplicate outputs. |

These are manual acceptance procedures. Passing CI alone does not establish these results.
