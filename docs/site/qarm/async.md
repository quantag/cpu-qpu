# Asynchronous execution: `QSUBMIT`, `QPOLL`, `QWAIT`

A QPU job waits in a queue, from seconds to hours. A program that should keep working meanwhile needs the
asynchrony in the instruction set, not hidden in the runtime. The Async profile (opcodes 0x12–0x14) gives any
instruction an asynchronous form, as CUDA-Q's `sample_async` and Qiskit's `job.result()` do, but at the
instruction level.

## The request

```c
typedef struct { uint32_t opcode, state; uint64_t x[6]; double d[2]; uint64_t ticket; } qarm_request;  /* 80 bytes */
```

A request holds one instruction (its opcode) and its input registers (`x[1..5]` for X1–X5, `d[0..1]` for D0–D1).

| Opcode | Name | In | Out |
| --- | --- | --- | --- |
| 0x12 | `QSUBMIT` | `X1` = `qarm_request *` | `W0 = 1`: taken (`state` 0 running, or already 1); `W0 = 2`: refused |
| 0x13 | `QPOLL` | `X1` = the request | `W0 = 1`, `W1` = `state` (1: done); never waits |
| 0x14 | `QWAIT` | `X1` = the request | `W0 = 1` once `state` is 1 |

The rules:

- The runtime reads all of the instruction's inputs, registers and memory, at `QSUBMIT`.
- When `state` becomes 1, `x[0]` holds the instruction's `W0`, `x[1..5]` and `d[0..1]` hold its output registers,
  and its memory outputs are written.
- Until then the program must not read the outputs or modify the request. `ticket` belongs to the runtime.
- `QSUBMIT` of `QSUBMIT`, `QPOLL` or `QWAIT` is refused.
- A runtime may complete any request at `QSUBMIT`. It should run QPU jobs (`QEXPECTN` at least) asynchronously.

## The C API

```c
int  qarm_submit(qarm_request *r);   /* 1: taken; 0: not executed (no runtime, or not async) */
int  qarm_poll(qarm_request *r);     /* 1 done, 0 running; never waits */
void qarm_wait(qarm_request *r);
```

For the common case, an energy batch, `qarm.h` has a helper that works in every build:

```c
qarm_job *j = qarm_expect_n_async(&v, thetas, k);   /* sent; on a QPU it is now in the queue */
while (qarm_job_ready(j) == 0)
    do_other_work();                                 /* the CPU keeps working */
qarm_job_wait(j, energies, errors);                  /* the results; frees the job */
```

| Build | What happens |
| --- | --- |
| arm64 packets under QEMU with libqarm on `ibm` | the batch goes out with `QSUBMIT` and is polled with `QPOLL`: the job really runs while the program does |
| libqarm, native (`-DQARM_RUNTIME`) on `ibm` | `qarm_job_ready` polls IBM once and never waits |
| `qarm_exec.py`, other backends, other instructions | the request completes at `QSUBMIT`, so the job is ready at once |
| plain CPU | `W0 = 0`; `qarm.h` computes the batch itself |

If the runtime does not execute a submitted request, `qarm_job_wait` computes the batch on the CPU, so the program
always gets its energies.

## Synchronous instructions on a QPU

Without `QSUBMIT`, an instruction waits at its packet until the job is done, as a CPU waits on a slow device. The
runtimes make this cheap:

- **One job per instruction.** On a QPU `QSEARCH` sends one job with Grover's circuit for every iteration count,
  rather than one per adaptive round. `QEXPECTN`, `QGRAD`'s parameter shifts and `QEVOLVE`'s times are each one job.
- **The job id is reported as soon as it is sent**, so it can be followed on the IBM Quantum dashboard.
- **`QSESSION`** keeps the queue away between the jobs of an optimizer loop where the plan allows sessions.

`tests/test_libqarm.py` checks the async program against a mock of IBM's REST API (`tests/ibm_mock.py`): it polls
the job while the job is queued and running.
