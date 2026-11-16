# AquaTap low-power task for a real Hapimatic session

Read `docs/low-power-checkoff-2.md` and `hapimatic/README.md`. Review and
validate PWR-01 through PWR-07 with the actual board and PPK2. Preserve this
Hapimatic session, its requirements, tool calls, measurements and fixes.

1. Inspect the toolchain, trusted key and available instruments. The bench
   CLI can build, flash, capture Saleae and compare power CSVs; it does not
   operate a PPK2. Use the class PPK2 adapter if provided, or accurately
   record operator-led Power Profiler captures. Report missing access.
2. Choose baseline and optimized versions above any already installed image,
   with the optimized version higher. Build/flash/confirm the baseline first.
   Keep 20 ms IMU acquisition and the motion policy identical between builds.
3. Record matched real baseline power: whole XIAO at the 5 V input, PPK2 as
   sole power source, phone disconnected, board stationary, at least 40 s
   settling then 70 s capture. Save instrument settings and native/CSV data.
4. Build/flash/confirm `--profile low-power` with the same key. Repeat the
   power recording with the same conditions. Observe D3 high after the 30 s
   idle timeout and UART suspension; measure motion wake, continuing sample
   timing, phone reconnection and the signed update path.
5. Run `bench.py power` on those exports, using correct columns/units and
   matched 60 s windows. Inspect mean/peak current, charge, energy and
   percentage reduction. The manual gives no fixed percentage target.
6. Preserve failed results and iterate if needed. Update the README with
   measured values, limitations and links, and commit the evidence plus the
   actual Hapimatic session record. Do not infer hardware success from unit
   tests, a successful file copy, or an imported CSV alone.
