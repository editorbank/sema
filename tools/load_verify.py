# Нагрузочный генератор verify (aiohttp client).
# Запуск: python tools/load_verify.py <url> <api_key> <sid> <concurrency> <duration_sec>
import asyncio, sys, time
import aiohttp

async def worker(url, key, sid, sem, stop):
    n = 0
    async with aiohttp.ClientSession() as s:
        while not stop.is_set():
            async with sem:
                async with s.get(url, headers={"X-Api-Key": key, "Cookie": f"X-Session={sid}"}) as r:
                    n += 1
    return n

async def main():
    url, key, sid, conc, dur = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
    stop = asyncio.Event()
    sem = asyncio.Semaphore(conc)
    t0 = time.monotonic()
    tasks = [asyncio.create_task(worker(url, key, sid, sem, stop)) for _ in range(conc)]
    await asyncio.sleep(dur)
    stop.set()
    total = sum(await asyncio.gather(*tasks))
    dt = time.monotonic() - t0
    print(f"{total} requests in {dt:.1f}s -> {total/dt:.0f} rps")

asyncio.run(main())
