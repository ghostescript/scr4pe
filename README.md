# scr4pe
A Fast Powerful Scraper/Crawler That Provides Everything You Need To Make Your Specific Scan Produce Results.

<br>

```bash
git clone https://github.com/ghostescript/scr4pe
cd scr4pe
python crawln.py -h
```

<br>

# Help Message 
```
┌──(kali㉿localhost)-[~/scr4pe]
└─$ python crawln.py -h
usage: crawln.py [-h] [-d DEPTH] [-w WORKERS] [-od OUTPUT_DIR] [-of OUTPUT_FILE] [-a] [-e [EXTENSIONS ...]] [-f {json,xml,csv,html,cef}] [-ua USER_AGENT] [-rua] [-p PROXY] [-pf PROXY_FILE] [-rh REFERER] [-mnd MIN_DELAY] [-mxd MAX_DELAY] [-dns [DNS_RECORDS ...]] [-nr] [-sr] [-req] [-v] [-q]
                 url

 A Fast Powerful Scraper/Crawler That Provides Everything You Need To Make Your Specific Scan Produce Results You Can Trust.

positional arguments:
  URL

options:
  -h, --help
                        show this help message and exit
  -d, --depth DEPTH
                        Maximum crawl depth (default: 1).
  -w, --workers WORKERS
                        Number of worker threads (default: 10).
  -od, --output OUTPUT_DIR
                        Directory to save downloaded files (default: None).
  -of, --output-file OUTPUT_FILE
                        Specify the output file name. Will save in the format specified by --format (default: None).
  -a, --all-domains
                        Allow crawling to different domains (default: only same domain).
  -e, --extensions [EXTENSIONS ...]
                        List of file extensions to download (e.g., .pdf .jpg .png) or 'all' to download all files with extensions (default: None).
  -f, --format {json,xml,csv,html,cef}
                        Output format (json, xml, csv, html, cef) (default: None).
  -ua, --user-agent USER_AGENT
                        Set a custom User-Agent string (default: GeminiCrawler/1.0).
  -rua, --random-user-agent
                        Use a random user agent for each request (default: False).
  -p, --proxy PROXY
                        Specify a proxy (e.g., http://host:port or socks5://host:port).
  -pf, --proxy-file PROXY_FILE
                        Path to a file containing a list of proxies (one per line).
  -rh, --referer REFERER
                        Set a custom Referer header.
  -mnd, --min-delay MIN_DELAY
                        Minimum delay in seconds between requests (default: 0).
  -mxd, --max-delay MAX_DELAY
                        Maximum delay in seconds between requests (default: 0).
  -dns, --dns-records [DNS_RECORDS ...]
                        List of DNS record types to fetch (e.g., A AAAA CNAME MX NS TXT SOA) or 'ALL' for common types. If the flag is used without values, a message will be displayed.
  -nr, --no-robots
                        Ignore robots.txt rules (default: False).
  -sr, --show-robots
                        Display the content of robots.txt files (default: False).
  -req, --show-requests
                        Display detailed HTTP/HTTPS request information (Request Line, Headers, Body).
  -v, --verbose
                        Enable verbose output (default: False).
  -q, --quiet
                        Suppress most output and show a progress spinner (overrides --verbose).
```

<br>

# Updated On
``Nov 3, 2025``

<br>
