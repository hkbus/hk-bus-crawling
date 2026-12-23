# -*- coding: utf-8 -*-
import asyncio
import csv
import json
import logging
import httpx

from crawl_utils import emitRequest

LINES_CSV_URL = 'https://opendata.mtr.com.hk/data/mtr_lines_and_stations.csv'
FARES_CSV_URL = 'https://opendata.mtr.com.hk/data/mtr_lines_fares.csv'


async def getMtrFares():
  async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, pool=None)) as a_client:
    lines_resp = await emitRequest(LINES_CSV_URL, a_client)
    lines_resp.encoding = 'utf-8-sig'
    lines_reader = csv.reader(lines_resp.text.splitlines())
    next(lines_reader, None)

    # Map regular MTR station codes to numeric station IDs.
    # Skip AEL because its IDs (44, 45, 46 for HOK/KOW/TSY) are absent from
    # mtr_lines_fares.csv, while the TCL IDs (39, 40, 42) are present.
    code_to_id = {}
    for row in lines_reader:
      if len(row) != 7:
        continue
      route, _bound, stop_code, stop_id, _chn, _eng, _seq = row
      route = route.strip()
      stop_code = stop_code.strip()
      stop_id = stop_id.strip()
      if not route or route == 'AEL' or not stop_code or not stop_id:
        continue
      code_to_id[stop_code] = stop_id

    fares_resp = await emitRequest(FARES_CSV_URL, a_client)
    fares_resp.encoding = 'utf-8-sig'
    fares_reader = csv.DictReader(fares_resp.text.splitlines())

    fare_by_id = {}
    fare_ids = set()
    for row in fares_reader:
      src = row['SRC_STATION_ID'].strip()
      dst = row['DEST_STATION_ID'].strip()
      if not src or not dst:
        continue
      fare_ids.add(src)
      fare_ids.add(dst)
      if src == dst:
        continue
      fare_by_id[(src, dst)] = float(row['OCT_ADT_FARE'])

    stations = sorted(
        code for code, stop_id in code_to_id.items() if stop_id in fare_ids
    )

    fares = []
    for i, src_code in enumerate(stations):
      src_id = code_to_id[src_code]
      row = []
      for dst_code in stations[i + 1:]:
        dst_id = code_to_id[dst_code]
        val = fare_by_id.get((src_id, dst_id))
        if val is None:
          val = fare_by_id.get((dst_id, src_id))
        row.append(val)
      fares.append(row)

    payload = {
        "stations": stations,
        "fares": fares,
    }
    with open('fares.mtr.json', 'w', encoding='UTF-8') as f:
      f.write(json.dumps(payload, separators=(',', ':'), ensure_ascii=False))

    logging.getLogger(__name__).info(
        'Wrote fares.mtr.json with %d stations', len(stations))


if __name__ == '__main__':
  logging.basicConfig(level=logging.INFO)
  logging.getLogger('httpx').setLevel(logging.WARNING)
  asyncio.run(getMtrFares())
