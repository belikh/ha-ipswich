.. raw:: html

   <p align="right">
     <picture>
       <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/belikh/design/latest/packages/graphics/logo/jupiter-logo-dark.svg">
       <img alt="jupiter.au" src="https://raw.githubusercontent.com/belikh/design/latest/packages/graphics/logo/jupiter-logo-light.svg" width="260">
     </picture>
   </p>

   <h1>Ipswich City Council</h1>

.. meta::
   :description: Home Assistant integration for Ipswich City Council, Queensland. Monitors live road incidents, QFD bushfire warnings, Energex power outages, evacuation centres, fire danger ratings, BoM Amberley weather, DESI air quality, Seqwater dam levels, capital projects, libraries, Queensland holidays, and an optional manual waste schedule.

Home Assistant integration for **Ipswich City Council**, Queensland. Every live feed is public and token-free, with no API keys or add-ons.

`Install`_ · `Configuration`_ · `Entities`_ · `Automations`_ · `Develop`_ · `Licence`_

|

.. raw:: html

   <p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/rule/end-dark.svg"><img alt="" src="https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/rule/end-light.svg" width="50%"></picture></p>

Install
-------

1. In HACS, add custom repository ``https://github.com/belikh/ha-ipswich`` as type **Integration**.
2. Install **Ipswich City Council** and restart Home Assistant.
3. Open **Settings > Devices & Services > Add integration** and select **Ipswich City Council**.

|

Configuration
-------------

Setup uses one screen with **Options** and **Reconfigure** support. Each Home Assistant zone can be added once.

.. list-table::
   :header-rows: 1

   * - Field
     - Default
     - Purpose
   * - |pin-l| |pin-d| Zone
     - ``zone.home``
     - Supplies latitude and longitude for proximity filtering and nearest-station lookups.
   * - |block-l| |block-d| Local radius
     - ``5.0 km``
     - Filters road incidents, council outages, and capital projects (0.5 to 50 km).
   * - |alert-l| |alert-d| Bushfire warning radius
     - ``25.0 km``
     - Filters Queensland Fire Department bushfire warnings (5 to 100 km).
   * - |calendar-l| |calendar-d| Bin collection day
     - Unset
     - Optional manual weekday to create waste sensors, bin-night alerts, and a waste calendar.
   * - |refresh-l| |refresh-d| Recycling fortnight
     - Unset
     - Optional manual ``WEEK 1`` or ``WEEK 2`` anchor (``WEEK 1`` starts 5 January 2026).

Adjust polling intervals anytime under **Configure**. Emergency defaults to 10 minutes (5 to 60). Weather and air defaults to 30 minutes (15 to 180), with Seqwater dams refreshed every 6 hours. Community defaults to 6 hours (1 to 48).

|

Entities
--------

Entities are grouped into up to 6 Home Assistant service devices.

.. list-table::
   :header-rows: 1

   * - Device
     - Platforms
     - Entities
   * - |alert-l| |alert-d| Ipswich Emergency
     - sensor, binary_sensor, geo_location
     - Council and TMR road incidents, QFD bushfire warnings, evacuation centres, council outages, Energex power outages and affected customers, disaster bulletins, school closures, LDCC activation level, Southeast Coast fire danger rating (``QLD_FW015`` with total fire ban), BoM QLD weather warnings, and Map pins for active fires and road incidents.
   * - |refresh-l| |refresh-d| Ipswich Weather & Air
     - sensor
     - BoM Amberley station (``94568``) temperature, apparent temperature, humidity, wind speed, wind gust, pressure, and rain since 9am. Nearest QLD DESI air quality station (such as Raceview or Mutdapilly) overall rating, PM2.5, and PM10 with ozone, NO2, SO2, and visibility attributes.
   * - |database-l| |database-d| Ipswich Water
     - sensor
     - Seqwater dam levels for Wivenhoe, Somerset, Moogerah, Atkinson, and Lake Manchester, with volume ML, capacity ML, observation time, and source ID attributes.
   * - |file-l| |file-d| Ipswich Community
     - sensor
     - Active council capital projects inside the local radius (excluding historic and completed phases from the main count, with full phase breakdown in attributes), nearest branch library, and nearest mobile library stop.
   * - |bell-l| |bell-d| Ipswich Holidays
     - binary_sensor, calendar
     - ``QLD public holiday``, ``QLD school holidays``, and combined ``QLD holidays`` calendar using ``Australia/Brisbane`` local dates.
   * - |calendar-l| |calendar-d| Ipswich Waste
     - sensor, binary_sensor, calendar
     - Created when you set a manual bin collection day: next bin, recycling, and organics dates, bin day, this week's bins, put-bins-out-tonight binary sensors, and ``Waste collection`` calendar.

.. raw:: html

   <table>
     <tr align="left"><th>Upstream data caveats</th></tr>
     <tr><td>

Ipswich City Council does not publish waste collection schedules in open data; the council website blocks automated access with HTTP 403 and the Ipswich Bin App uses a proprietary backend. Set bin day and recycling fortnight manually if you want the Waste device. The ``rainfall_heights.json`` feed on the disaster dashboard reports Fitzroy River gauges in Rockhampton, so this integration excludes it. The 2019 electoral boundaries file on ``data.gov.au`` predates the 2020 four-division redistribution and is also excluded. Public-holiday bin shifts are not modelled.

.. raw:: html

   </td></tr>
   </table>

|

Automations
-----------

.. code-block:: yaml

   alias: "Ipswich Emergency Alert"
   trigger:
     - trigger: state
       entity_id:
         - binary_sensor.ipswich_emergency_bushfire_warning_nearby
         - binary_sensor.ipswich_emergency_flooded_roads_nearby
         - binary_sensor.ipswich_emergency_power_outage_active
       to: "on"
   action:
     - action: notify.mobile_app_phone
       data:
         title: "Ipswich alert"
         message: "{{ trigger.to_state.attributes.friendly_name }} is active."

.. code-block:: yaml

   alias: "Ipswich Bin Night Reminder"
   trigger:
     - trigger: time
       at: "18:00:00"
   condition:
     - condition: state
       entity_id: binary_sensor.ipswich_waste_put_bins_out_tonight
       state: "on"
   action:
     - action: notify.mobile_app_phone
       data:
         title: "Put the bins out tonight"
         message: "Collection tomorrow: {{ states('sensor.ipswich_waste_this_week_s_bins') }}"

|

Develop
-------

.. code-block:: sh

   uv sync
   uv run ruff check .
   uv run ruff format --check .
   uv run mypy custom_components
   uv run pytest

The ``ci``, ``hacs``, and ``hassfest`` workflows in ``.github/workflows/`` run linting, formatting, typing, tests, HACS validation, and Hassfest on GitHub. All unit tests run offline with synthetic fixtures modelled on verified upstream payloads.

|

.. raw:: html

   <p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/rule/end-dark.svg"><img alt="" src="https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/rule/end-light.svg" width="50%"></picture></p>

Licence
-------

MIT. Unofficial; not endorsed by Ipswich City Council, Seqwater, Energex, or the Queensland Government. Data sources: Ipswich City Council Traffic Dashboard, Disaster Dashboard, and Open Data (CC BY), Queensland Fire Department, Bureau of Meteorology, Queensland DESI Air Quality, Seqwater, Queensland Department of Education, and Nager.Date.

|

.. raw:: html

   <p align="right"><sub>jupiter.au</sub></p>

.. |pin-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/pin-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |pin-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/pin-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
.. |block-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/block-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |block-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/block-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
.. |alert-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/alert-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |alert-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/alert-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
.. |calendar-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/calendar-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |calendar-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/calendar-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
.. |refresh-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/refresh-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |refresh-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/refresh-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
.. |database-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/database-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |database-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/database-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
.. |file-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/file-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |file-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/file-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
.. |bell-l| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/bell-light.svg#gh-light-mode-only
   :width: 20
   :alt:
.. |bell-d| image:: https://raw.githubusercontent.com/belikh/design/latest/packages/github/graphics/icon/bell-dark.svg#gh-dark-mode-only
   :width: 20
   :alt:
