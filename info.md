# Ipswich City Council

Home Assistant integration for **Ipswich City Council**, Queensland. Every live feed is public and token-free, with no API keys or add-ons.

## Devices and entities

- **Ipswich Emergency**: council and TMR road incidents, QFD bushfire warnings, evacuation centres, council outages, and Energex unplanned power outages. Also tracks disaster bulletins, school closures, LDCC activation level, Southeast Coast fire danger rating (`QLD_FW015`), BoM Queensland weather warnings, and map pins for active fires and road incidents.
- **Ipswich Weather & Air**: BoM Amberley (`94568`) temperature, apparent temperature, humidity, wind speed, wind gust, pressure, and rain since 9am. Nearest Queensland DESI air quality station overall rating, PM2.5, and PM10.
- **Ipswich Water**: Seqwater dam levels for Wivenhoe, Somerset, Moogerah, Atkinson, and Lake Manchester, with volume ML, capacity ML, observation time, and source ID attributes.
- **Ipswich Community**: active council capital projects inside the local radius, nearest branch library, and nearest mobile library stop.
- **Ipswich Holidays**: `QLD public holiday`, `QLD school holidays`, and combined `QLD holidays` calendar using `Australia/Brisbane` local dates.
- **Ipswich Waste**: enabled when you configure a manual bin collection day (Ipswich City Council does not publish an open waste API).

## Configuration

Add the integration under **Settings > Devices & Services > Add integration** and select a Home Assistant zone. Adjust radii, optional manual bin schedule, and polling intervals anytime under **Configure** or **Reconfigure**.

See the [repository README](https://github.com/belikh/ha-ipswich) for automation examples, data caveats, and development commands.
