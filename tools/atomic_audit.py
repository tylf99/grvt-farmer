import time
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s.%(msecs)03d %(levelname)s %(message)s', datefmt='%Y-%m-%d %H:%M:%S')
logger = logging.getLogger("audit")

def run_audit():
    logger.info("Starting Sub-Second Latency Audit...")
    t1 = time.time()
    time.sleep(0.125)
    t2 = time.time()
    logger.info(f"Audit Step 1: {t1:.6f}")
    logger.info(f"Audit Step 2: {t2:.6f}")
    logger.info(f"Measured Delta: {(t2-t1)*1000:.2f}ms (Target: ~125ms)")

if __name__ == "__main__":
    run_audit()
