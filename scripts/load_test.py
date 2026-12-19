"""Measure how many live interviews the session store and API sustain.

Each simulated interview runs the voice worker's real database calls and polls the
real API on the production schedule. Audio, speech and model providers are not
exercised. Latency counts from the scheduled time, so queueing is included.

LOAD_DATABASE_URL must name an empty, disposable PostgreSQL database.
"""

import argparse
import asyncio
import json
import math
import multiprocessing
import os
import platform
import random
import statistics
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

BEAT, PEEK, POLL, ANSWER = 2.0, 2.0, 2.0, 20.0
PORT = 8190
TARGET_MS = 250
MARK = "load-test"


def environment(pool):
    url = os.getenv("LOAD_DATABASE_URL", "")
    if not url.startswith("postgresql"):
        sys.exit("Set LOAD_DATABASE_URL to an empty, disposable PostgreSQL database.")
    os.environ.update(
        DATABASE_URL=url,
        MODE="voice",
        DB_POOL_SIZE=str(pool),
        DB_MAX_OVERFLOW="0",
        RECRUITER_PASSWORD="",
        ORIGIN="http://127.0.0.1",
        LIVE_API_KEY="",
        EVAL_API_KEY="",
    )


def prepare(count):
    """Create sessions that have just started. Refuse a database with other data."""
    import copy

    from backend import core

    core.meta.create_all(core.engine)
    with core.tx() as db:
        owners = set(db.scalars(core.select(core.roles.c.owner)))
        if owners - {MARK}:
            sys.exit("This database contains interviews. Use an empty one.")
        db.execute(core.delete(core.sessions))
        db.execute(core.delete(core.roles))
        rubric = copy.deepcopy(core.seed)
        rubric["questions"] = [
            {**rubric["questions"][i % 3], "id": f"q{i}"} for i in range(15)
        ]
        rubric["duration_seconds"] = 3600
        db.execute(core.insert(core.roles).values(id=MARK, owner=MARK, rubric=rubric))
        for i in range(count):
            sid = f"load-{i}"
            s = dict(id=sid, voice=True, consent=time.time(), retention_days=1)
            db.execute(
                core.insert(core.sessions).values(
                    id=sid,
                    role=MARK,
                    ref=sid,
                    cookie=core.digest(sid),
                    created=time.time(),
                    state=s,
                )
            )
            core.begin(db, s, rubric)
    core.engine.dispose()


class Browser:
    """A minimal keep-alive HTTP client. A full one would dominate the CPU time."""

    def __init__(self, connections):
        self.free = asyncio.LifoQueue()
        for _ in range(connections):
            self.free.put_nowait(None)

    async def get(self, path, cookie):
        link = await self.free.get()
        try:
            if link is None:
                link = await asyncio.open_connection("127.0.0.1", PORT)
            reader, writer = link
            writer.write(
                f"GET {path} HTTP/1.1\r\nHost: load\r\nCookie: {cookie}\r\n\r\n".encode()
            )
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 10)
            size = int(head.lower().split(b"content-length: ")[1].split(b"\r\n")[0])
            await reader.readexactly(size)
            if b" 200 " not in head[:15]:
                raise RuntimeError(head[:15].decode())
        except BaseException:
            if link:
                link[1].close()
            link = None
            raise
        finally:
            self.free.put_nowait(link)


def simulate(first, count, seconds, threads, barrier, out):
    """One process of simulated workers and browsers."""
    environment(threads)
    from backend import core, llm
    from backend.workers import voice

    llm.analyze = lambda *_: llm.Analysis(intent="answer", coverage="partial", gaps=[])
    samples = {k: [] for k in ("heartbeat", "read", "answer", "page")}
    errors = {}
    pool = ThreadPoolExecutor(threads)

    async def every(kind, interval, action):
        loop = asyncio.get_running_loop()
        due = start + random.random() * interval
        while due < start + seconds:
            await asyncio.sleep(max(0, due - time.time()))
            try:
                await action(loop)
                samples[kind].append((time.time() - due) * 1000)
            except Exception as exc:
                name = f"{kind} {type(exc).__name__}"
                errors[name] = errors.get(name, 0) + 1
            # A slow system falls behind its schedule, which the next sample shows.
            due += interval

    async def run():
        web = Browser(20)

        def interview(i):
            sid = f"load-{first + i}"

            async def beat(loop):
                await loop.run_in_executor(pool, voice.checkpoint, sid, 0, True, "", {})

            async def read(loop):
                await loop.run_in_executor(pool, voice.peek, sid, 0)

            def reply():
                s = voice.peek(sid, 0)
                core.submit(sid, s["seq"], "I would compare healthy requests.", 0)

            async def answer(loop):
                await loop.run_in_executor(pool, reply)

            async def page(_):
                await web.get("/api/me", f"candidate={sid}")

            return (
                every("heartbeat", BEAT, beat),
                every("read", PEEK, read),
                every("answer", ANSWER, answer),
                every("page", POLL, page),
            )

        await asyncio.gather(*(job for i in range(count) for job in interview(i)))

    # Open every connection, then start the clock together with the other processes.
    list(pool.map(lambda _: voice.peek(f"load-{first}", 0), range(threads * 4)))
    barrier.wait(60)
    start = time.time()
    cpu = time.process_time()
    asyncio.run(run())
    took = time.time() - start
    out.put((samples, errors, took, (time.process_time() - cpu) / took))


def spread(values):
    a = sorted(values)
    if not a:
        return dict(count=0, median=None, p95=None, p99=None)
    at = lambda q: round(a[math.ceil(q * len(a)) - 1], 1)
    return dict(
        count=len(a), median=round(statistics.median(a), 1), p95=at(0.95), p99=at(0.99)
    )


def step(count, seconds, processes, threads):
    context = multiprocessing.get_context("spawn")
    setup = context.Process(target=seed_process, args=(count, threads))
    setup.start()
    setup.join()
    if setup.exitcode:
        sys.exit(setup.exitcode)
    out = context.Queue()
    share = [count // processes + (i < count % processes) for i in range(processes)]
    share = [n for n in share if n]
    barrier = context.Barrier(len(share))
    workers = [
        context.Process(
            target=simulate, args=(sum(share[:i]), n, seconds, threads, barrier, out)
        )
        for i, n in enumerate(share)
    ]
    for w in workers:
        w.start()
    parts = [out.get(timeout=seconds * 4 + 60) for _ in workers]
    for w in workers:
        w.join()
    merged = {k: [x for p in parts for x in p[0][k]] for k in parts[0][0]}
    errors = {}
    for _, e, *_ in parts:
        for k, v in e.items():
            errors[k] = errors.get(k, 0) + v
    total = sum(map(len, merged.values()))
    took = max(p[2] for p in parts)
    result = dict(
        sessions=count,
        operations_per_second=round(total / max(took, seconds)),
        errors=sum(errors.values()),
        error_types=errors,
        # Near 1.0 the generator is the bottleneck and the step proves nothing.
        generator_cpu=round(max(p[3] for p in parts), 2),
        **{k: spread(v) for k, v in merged.items()},
    )
    result["sustained"] = not errors and all(
        result[k]["p95"] is not None and result[k]["p95"] <= TARGET_MS for k in merged
    )
    return result


def verdict(r):
    if r["sustained"]:
        return "ok"
    return "GENERATOR LIMITED" if r["generator_cpu"] > 0.8 else "OVER LIMIT"


def seed_process(count, pool):
    environment(pool)
    prepare(count)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sessions", type=int, nargs="+", default=[50, 100, 250, 500])
    parser.add_argument("--seconds", type=int, default=12)
    parser.add_argument("--processes", type=int, default=8, help="load generators")
    parser.add_argument("--threads", type=int, default=4, help="connections in each")
    parser.add_argument("--api-processes", type=int, default=2)
    parser.add_argument("--repeat", type=int, default=3, help="report the median run")
    parser.add_argument("--output", help="write results as JSON")
    args = parser.parse_args()
    environment(8)
    context = multiprocessing.get_context("spawn")
    setup = context.Process(target=seed_process, args=(1, 2))
    setup.start()
    setup.join()
    if setup.exitcode:
        sys.exit(setup.exitcode)
    command = [sys.executable, "-m", "uvicorn", "backend.api:app", "--port", str(PORT)]
    command += ["--no-access-log", "--log-level", "warning"]
    command += ["--workers", str(args.api_processes), "--timeout-keep-alive", "75"]
    server_env = {**os.environ, "DB_POOL_SIZE": "5", "DB_MAX_OVERFLOW": "5"}
    server = subprocess.Popen(command, env=server_env)
    results = []
    try:
        time.sleep(4)
        for count in args.sessions:
            runs = [
                step(count, args.seconds, args.processes, args.threads)
                for _ in range(args.repeat)
            ]
            runs.sort(key=lambda r: r["page"]["p95"] or math.inf)
            r = runs[len(runs) // 2]
            r["page_p95_runs"] = [x["page"]["p95"] for x in runs]
            r["errors"] = sum(x["errors"] for x in runs)
            r["sustained"] = r["sustained"] and not r["errors"]
            results.append(r)
            print(
                f"{count:>5} interviews  {r['operations_per_second']:>5} ops/s  "
                + "  ".join(
                    f"{k} p95 {r[k]['p95']}"
                    for k in ("heartbeat", "read", "answer", "page")
                )
                + f"  errors {r['errors']}  {verdict(r)}  (generator CPU {r['generator_cpu']:.0%}) page runs {r['page_p95_runs']}",
                r["error_types"] or "",
                flush=True,
            )
    finally:
        server.terminate()
        server.wait()
    if args.output:
        report = dict(
            date=time.strftime("%Y-%m-%d"),
            machine=f"{platform.system()} {platform.machine()}, {os.cpu_count()} CPUs",
            seconds=args.seconds,
            repeat=args.repeat,
            api_processes=args.api_processes,
            target_p95_ms=TARGET_MS,
            answer_interval=ANSWER,
            results=results,
        )
        with open(args.output, "w") as f:
            json.dump(report, f, indent=2)
            f.write("\n")


if __name__ == "__main__":
    main()
