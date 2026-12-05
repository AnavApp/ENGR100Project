#!/bin/bash
# Run this while on ENGR100-400. It saves the results to net_check_log.txt
# (next to this script) so Claude can read them after you switch back to MWireless.
#   bash "final project code/net_check.sh"
cd "$(dirname "$0")"
LOG=net_check_log.txt
{
  echo "=== net check $(date) ==="
  echo "--- laptop Wi-Fi address (should start 192.168.50.)"
  ipconfig getifaddr en0
  for ip in 192.168.50.1 192.168.50.227 192.168.50.228; do
    echo "--- ping $ip"
    ping -c 3 -t 5 "$ip" | tail -2
  done
  echo "--- camera web server (port 80) on .227"
  curl -s -o /dev/null -m 5 -w "HTTP %{http_code}\n" http://192.168.50.227/ || echo "no answer"
  echo "--- control port 5005 on .227"
  nc -z -w 5 192.168.50.227 5005 && echo "open" || echo "closed / no answer"
  echo "--- devices the laptop has seen on 192.168.50.x"
  arp -a | grep "192.168.50." || echo "none"
  echo
} 2>&1 | tee -a "$LOG"
echo "Saved to $(pwd)/$LOG"
