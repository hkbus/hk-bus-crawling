# -*- coding: utf-8 -*-
import asyncio
import csv
import json
import logging
import httpx

from crawl_utils import emitRequest

LINES_CSV_URL = 'https://opendata.mtr.com.hk/data/mtr_lines_and_stations.csv'
MTR_FARES_CSV_URL = 'https://opendata.mtr.com.hk/data/mtr_lines_fares.csv'
AEL_FARES_CSV_URL = 'https://opendata.mtr.com.hk/data/airport_express_fares.csv'
LR_FARES_CSV_URL = 'https://opendata.mtr.com.hk/data/light_rail_fares.csv'


def write_upper_triangle_fares(filename, stations, id_by_code, fare_by_id):
  fares = []
  for i, src_code in enumerate(stations):
    src_id = id_by_code[src_code]
    row = []
    for dst_code in stations[i + 1:]:
      dst_id = id_by_code[dst_code]
      val = fare_by_id.get((src_id, dst_id))
      if val is None:
        val = fare_by_id.get((dst_id, src_id))
      row.append(val)
    fares.append(row)

  payload = {
      "stations": stations,
      "fares": fares,
  }
  with open(filename, 'w', encoding='UTF-8') as f:
    f.write(json.dumps(payload, separators=(',', ':'), ensure_ascii=False))

  logging.getLogger(__name__).info(
      'Wrote %s with %d stations', filename, len(stations))


async def getMtrFares():
  async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, pool=None)) as a_client:
    lines_resp = await emitRequest(LINES_CSV_URL, a_client)
    lines_resp.encoding = 'utf-8-sig'
    lines_reader = csv.reader(lines_resp.text.splitlines())
    next(lines_reader, None)

    # Separate regular MTR IDs from AEL IDs because HOK/KOW/TSY use
    # TCL IDs (39, 40, 42) in mtr_lines_fares.csv and AEL IDs (44, 45, 46)
    # in airport_express_fares.csv.
    mtr_code_to_id = {}
    ael_code_to_id = {}
    for row in lines_reader:
      if len(row) != 7:
        continue
      route, _bound, stop_code, stop_id, _chn, _eng, _seq = row
      route = route.strip()
      stop_code = stop_code.strip()
      stop_id = stop_id.strip()
      if not route or not stop_code or not stop_id:
        continue
      if route == 'AEL':
        ael_code_to_id[stop_code] = stop_id
      else:
        mtr_code_to_id[stop_code] = stop_id

    # 1) Regular MTR lines adult Octopus fares
    mtr_resp = await emitRequest(MTR_FARES_CSV_URL, a_client)
    mtr_resp.encoding = 'utf-8-sig'
    mtr_fare_by_id = {}
    mtr_fare_ids = set()
    for row in csv.DictReader(mtr_resp.text.splitlines()):
      src = row['SRC_STATION_ID'].strip()
      dst = row['DEST_STATION_ID'].strip()
      if not src or not dst:
        continue
      mtr_fare_ids.add(src)
      mtr_fare_ids.add(dst)
      if src == dst:
        continue
      mtr_fare_by_id[(src, dst)] = float(row['OCT_ADT_FARE'])

    mtr_stations = sorted(
        code for code,
        stop_id in mtr_code_to_id.items() if stop_id in mtr_fare_ids)
    write_upper_triangle_fares(
        'fares.mtr.json', mtr_stations, mtr_code_to_id, mtr_fare_by_id)

    # 2) Airport Express adult Octopus fares
    ael_resp = await emitRequest(AEL_FARES_CSV_URL, a_client)
    ael_resp.encoding = 'utf-8-sig'
    ael_fare_by_id = {}
    ael_fare_ids = set()
    for row in csv.DictReader(ael_resp.text.splitlines()):
      src = row['ST_FROM_ID'].strip()
      dst = row['ST_TO_ID'].strip()
      if not src or not dst:
        continue
      ael_fare_ids.add(src)
      ael_fare_ids.add(dst)
      if src == dst:
        continue
      ael_fare_by_id[(src, dst)] = float(row['OCT_ADT_FARE'])

    ael_stations = sorted(
        code for code,
        stop_id in ael_code_to_id.items() if stop_id in ael_fare_ids)
    write_upper_triangle_fares(
        'fares.ael.json', ael_stations, ael_code_to_id, ael_fare_by_id)

    # 3) Light Rail adult Octopus fares (keyed by LR<stop_id> matching
    # stopList)
    lr_resp = await emitRequest(LR_FARES_CSV_URL, a_client)
    lr_resp.encoding = 'utf-8-sig'
    lr_fare_by_id = {}
    lr_fare_ids = set()
    for row in csv.DictReader(lr_resp.text.splitlines()):
      src = row['from_station_id'].strip()
      dst = row['to_station_id'].strip()
      if not src or not dst:
        continue
      lr_fare_ids.add(src)
      lr_fare_ids.add(dst)
      if src == dst:
        continue
      lr_fare_by_id[(src, dst)] = float(row['fare_octo_adult'])

    lr_id_list = sorted(lr_fare_ids, key=lambda x: int(x))
    lr_stations = ['LR' + sid for sid in lr_id_list]
    lr_code_to_id = {'LR' + sid: sid for sid in lr_id_list}
    write_upper_triangle_fares(
        'fares.lightRail.json', lr_stations, lr_code_to_id, lr_fare_by_id)


if __name__ == '__main__':
  logging.basicConfig(level=logging.INFO)
  logging.getLogger('httpx').setLevel(logging.WARNING)
  asyncio.run(getMtrFares())
