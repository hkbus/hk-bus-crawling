# -*- coding: utf-8 -*-
import asyncio
import logging
from crawl_utils import emitRequest
from pyproj import Transformer
import json
import string
import httpx
import csv
import re

res = []
mtrStops = {}
epsgTransformer = Transformer.from_crs('epsg:2326', 'epsg:4326')


def normalize_zh(text):
  # MTR CSV uses 茘 (U+8318) while LandsD map.gov.hk uses 荔 (U+8354)
  return text.replace("茘", "荔")


def checkResult(results, candidates, stop, exit, barrierFree):
  candidate_set = {normalize_zh(q) for q in candidates}
  for result in results:
    if normalize_zh(result['nameZH']) in candidate_set:
      lat, lng = epsgTransformer.transform(result['y'], result['x'])
      res.append({
          "name_en": stop["name_en"],
          "name_zh": stop["name_tc"],
          "name": {
              "en": stop["name_en"],
              "zh": stop["name_tc"],
          },
          "exit": exit,
          "lat": lat,
          "lng": lng,
          "barrierFree": barrierFree,
      })
      return True
  return False


def matchStationExits(results, stop):
  matched = False
  base = '港鐵' + stop['name_tc'] + '站-'
  for char in string.ascii_uppercase:
    if checkResult(
            results,
            [base + char + '進出口', base + char + '出口'],
            stop,
            char,
            char in stop):
      matched = True
    for i in range(1, 10):
      exit_code = char + str(i)
      if checkResult(
              results,
              [base + exit_code + '進出口', base + exit_code + '出口'],
              stop,
              exit_code,
              exit_code in stop):
        matched = True
  return matched


async def main():
  a_client = httpx.AsyncClient(timeout=httpx.Timeout(30.0, pool=None))
  r = await emitRequest('https://opendata.mtr.com.hk/data/mtr_lines_and_stations.csv', a_client)
  r.encoding = 'utf-8'
  reader = csv.reader(r.text.strip().split("\n"))
  headers = next(reader, None)
  for entry in reader:
    if len(entry) < 6 or not entry[3]:
      continue
    mtrStops[entry[3]] = {
        "name_tc": entry[4],
        "name_en": entry[5],
    }

  r = await emitRequest("https://opendata.mtr.com.hk/data/barrier_free_facilities.csv", a_client)
  r.encoding = 'utf-8'
  reader = csv.reader(r.text.strip().split("\n"))
  for entry in reader:
    if len(entry) < 4:
      continue
    if entry[2] == 'Y' and entry[3] != '':
      for exit in re.findall(" [A-Z][\\d]*", entry[3]):
        if entry[0] in mtrStops:
          mtrStops[entry[0]][exit.strip()] = True

  # crawl exit geolocation
  for key, stop in mtrStops.items():
    q = '港鐵' + stop['name_tc'] + '站進出口'
    r = await emitRequest("https://www.map.gov.hk/gs/api/v1.0.0/locationSearch?q=" + q, a_client, headers={
        "User-Agent": ""  # python-httpx/0.25.2 is blocked
    })
    if not matchStationExits(r.json(), stop):
      # Border stations (e.g. Lo Wu, Lok Ma Chau) are indexed with "出口" instead
      # of "進出口"
      q_fallback = '港鐵' + stop['name_tc'] + '站出口'
      r = await emitRequest("https://www.map.gov.hk/gs/api/v1.0.0/locationSearch?q=" + q_fallback, a_client, headers={
          "User-Agent": ""
      })
      matchStationExits(r.json(), stop)

  with open('exits.mtr.json', 'w', encoding='UTF-8') as f:
    f.write(json.dumps(list(
        {(v['name']['zh'] + v['exit']): v for v in res}.values()), ensure_ascii=False))

if __name__ == '__main__':
  logging.basicConfig(level=logging.INFO)
  logging.getLogger('httpx').setLevel(logging.WARNING)
  asyncio.run(main())
