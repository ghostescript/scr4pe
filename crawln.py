import requests
import re
import os
import argparse
from bs4 import BeautifulSoup, Comment
from urllib.parse import urljoin, urlparse
from concurrent.futures import ThreadPoolExecutor
from queue import Queue
import threading
import sys
from urllib.robotparser import RobotFileParser
import json
import csv
import xml.etree.ElementTree as ET
import random
import time
import itertools
import socket
import dns.resolver
import dns.exception

class Colors:
    RED = '\033[91m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    MAGENTA = '\033[95m'
    CYAN = '\033[96m'
    WHITE = '\033[97m'
    GRAY = '\033[90m'
    ORANGE = '\033[38;5;208m'
    BOLD = '\033[1m'
    ENDC = '\033[0m'

class CustomHelpFormatter(argparse.HelpFormatter):
    def _format_action_invocation(self, action):
        if not action.option_strings: # Positional argument
            return f"{Colors.BOLD}{Colors.GREEN}{action.dest.upper()}{Colors.ENDC}" # Make positional arg bold green
        parts = []
        # handle groups of options this way

        parts = []
        # Determine if the argument takes a value
        takes_value = action.nargs not in [0, argparse.OPTIONAL]

        # Get the argument string (metavar)
        args_string = self._format_args(action, action.dest.upper()) if takes_value else ''

        for s in action.option_strings:
            if s.startswith('--'): # Long option
                if takes_value:
                    parts.append(f"{Colors.BOLD}{Colors.GREEN}{s}{Colors.ENDC} {Colors.BOLD}{Colors.CYAN}{args_string}{Colors.ENDC}")
                else:
                    parts.append(f"{Colors.BOLD}{Colors.GREEN}{s}{Colors.ENDC}")
            else: # Short option
                parts.append(f"{Colors.BOLD}{Colors.GREEN}{s}{Colors.ENDC}")
        return ', '.join(parts)

    def _strip_colors(self, s):
        return re.sub(r'\\033\[[0-9;]*m', '', s)

    def _action_max_width(self, actions):
        max_width = 0
        for action in actions:
            if action.help is not argparse.SUPPRESS:
                invocation = self._format_action_invocation(action)
                visible_len = len(self._strip_colors(invocation))
                max_width = max(max_width, visible_len)
        return max_width

    @property
    def _max_option_width(self):
        # (optionals_width, positionals_width)
        option_widths = self._action_max_width(self._optionals)
        positional_widths = self._action_max_width(self._positionals)
        return max(option_widths, positional_widths)

class RobustCrawler:
    COMMON_DNS_RECORD_TYPES = ['A', 'AAAA', 'CNAME', 'MX', 'NS', 'TXT', 'SOA']

    USER_AGENTS = [
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/58.0.3029.110 Safari/537.36',
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:53.0) Gecko/20100101 Firefox/53.0',
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/51.0.2704.79 Safari/537.36 Edge/14.14393',
        'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_12_5) AppleWebKit/603.2.4 (KHTML, like Gecko) Version/10.1.1 Safari/603.2.4',
        'Mozilla/5.0 (Windows NT 6.1; WOW64; Trident/7.0; AS; rv:11.0) like Gecko',
        'Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:53.0) Gecko/20100101 Firefox/53.0',
        'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_12_5) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/58.0.3029.110 Safari/537.36',
        'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/51.0.2704.103 Safari/537.36',
        'Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)',
        'Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)'
    ]

    def __init__(self, start_url, depth=2, workers=10, same_domain=True, extensions=None, user_agent=None, no_robots=False, output_dir=None, verbose=False, output_format=None, random_user_agent=False, output_file=None, proxy=None, referer=None, min_delay=0, max_delay=0, proxy_file=None, dns_records=None, show_robots=False, quiet=False, show_requests=False):
        self.start_url = start_url
        self.depth = depth
        self.workers = workers
        self.same_domain = same_domain
        self.extensions = extensions or []
        self.user_agent = user_agent or 'GeminiCrawler/1.0'
        self.no_robots = no_robots
        self.output_dir = output_dir
        self.verbose = verbose
        self.quiet = quiet # Initialize self.quiet here
        self.output_format = output_format
        self.random_user_agent = random_user_agent
        self.output_file = output_file
        self.proxy = proxy
        self.referer = referer
        self.min_delay = min_delay
        self.max_delay = max_delay
        self.proxy_file = proxy_file
        if dns_records is None: # Flag not used
            self.dns_records = []
        elif not dns_records: # Flag used without values (i.e., dns_records is [])
            if not self.quiet:
                print(f"{Colors.YELLOW}Warning: --dns-records flag used without specifying any record types. No DNS records will be fetched.{Colors.ENDC}")
            self.dns_records = []
        else: # Flag used with values
            self.dns_records = [r.upper() for r in dns_records]

        if "ALL" in self.dns_records:
            self.dns_records = self.COMMON_DNS_RECORD_TYPES
        self.show_robots = show_robots
        self.show_requests = show_requests
        self.quiet = quiet # Moved here
        if self.verbose and self.dns_records and not self.quiet:
            print(f"{Colors.BLUE}Configured to fetch DNS record types: {', '.join(self.dns_records)}{Colors.ENDC}")
        self.main_url_info_displayed = False
        self.scraped_data = {
            "links": set(),
            "emails": set(),
            "images": set(),
            "files": set(),
            "ip_info": {},
            "robots_txt_content": {},
            "requests": [] # New: To store request details
        }
        if self.quiet:
            self.verbose = False # Quiet mode overrides verbose
        self.spinner_active = False
        self.spinner_thread = None
        self.crawled_count = 0

        self.proxies = []
        if self.proxy_file:
            try:
                with open(self.proxy_file, 'r') as f:
                    self.proxies = [line.strip() for line in f if line.strip()]
                if not self.proxies and not self.quiet:
                    print(f"{Colors.YELLOW}Warning: Proxy file {self.proxy_file} is empty. No proxies will be used.{Colors.ENDC}")
            except FileNotFoundError:
                print(f"{Colors.RED}Error: Proxy file {self.proxy_file} not found.{Colors.ENDC}")
                self.proxies = []
        elif self.proxy:
            self.proxies.append(self.proxy)

        self.proxy_iterator = itertools.cycle(self.proxies) if self.proxies else None

        self.download_all_extensions = False
        if self.extensions and "all" in [ext.lower() for ext in self.extensions]:
            self.download_all_extensions = True
            self.extensions = [] # Clear extensions if all is specified

        self.domain = urlparse(start_url).netloc
        self.queue = Queue()
        self.queue.put((start_url, 0))
        self.visited = set([start_url])
        self.lock = threading.Lock()

        self.session = requests.Session()
        self.session.headers.update({'User-Agent': self.user_agent})
        if self.referer:
            self.session.headers.update({'Referer': self.referer})

        self.robot_parser = RobotFileParser()
        robots_txt_url = urljoin(self.start_url, 'robots.txt')
        self.robot_parser.set_url(robots_txt_url)

        # Always attempt to fetch robots.txt if show_robots is True, or if we are respecting robots.txt
        if self.show_robots or not self.no_robots:
            try:
                response = requests.get(robots_txt_url, headers={'User-Agent': self.user_agent})
                response.raise_for_status()
                robots_content = response.text
                self.scraped_data["robots_txt_content"][robots_txt_url] = robots_content

                if not self.no_robots: # Only parse if we are respecting robots.txt rules
                    self.robot_parser.parse(robots_content.splitlines()) # Use parse instead of read after fetching content
            except Exception as e:
                print(f"{Colors.RED}Error fetching or parsing robots.txt: {e}{Colors.ENDC}")



    def _display_request_info(self, method, url, headers, body=None):
        if not self.quiet:
            print(f"\n{Colors.MAGENTA}--- HTTP Request Details ---{Colors.ENDC}")
            print(f"{Colors.CYAN}Request Line:{Colors.ENDC}")
            print(f"  {method} {url} HTTP/1.1") # Assuming HTTP/1.1

            print(f"{Colors.CYAN}Headers:{Colors.ENDC}")
            for header, value in headers.items():
                print(f"  {header}: {value}")

            if body:
                print(f"{Colors.CYAN}Message Body:{Colors.ENDC}")
                print(f"  {body}")
            else:
                print(f"{Colors.CYAN}Message Body: (None for GET requests){Colors.ENDC}")
            print(f"{Colors.MAGENTA}--------------------------{Colors.ENDC}")

    def _display_response_info(self, response):
        if not self.quiet:
            print(f"\n{Colors.MAGENTA}--- HTTP Response Details ---{Colors.ENDC}")
            print(f"{Colors.CYAN}Status Line:{Colors.ENDC}")
            print(f"  HTTP/1.1 {response.status_code} {response.reason}")

            print(f"{Colors.CYAN}Headers:{Colors.ENDC}")
            for header, value in response.headers.items():
                print(f"  {header}: {value}")

            if response.text:
                print(f"{Colors.CYAN}Body Snippet (first 500 chars):{Colors.ENDC}")
                print(f"  {response.text[:500]}...")
            else:
                print(f"{Colors.CYAN}Body: (Empty){Colors.ENDC}")
            print(f"{Colors.MAGENTA}--------------------------{Colors.ENDC}")

    def _worker(self):
        while not self.queue.empty():
            try:
                url, current_depth = self.queue.get(timeout=1)
                if not self.no_robots and not self.robot_parser.can_fetch(self.user_agent, url):
                    if not self.quiet:
                        print(f"{Colors.YELLOW}Skipping (disallowed by robots.txt): {url}{Colors.ENDC}")
                    continue
                self.process_page(url, current_depth)
                with self.lock:
                    self.crawled_count += 1
                self.queue.task_done()
            except Queue.empty:
                break

    def process_page(self, url, current_depth):
        if not self.quiet:
            print(f"{Colors.CYAN}Scraping: {url} (Depth: {current_depth}){Colors.ENDC}")
        try:
            if self.min_delay > 0 or self.max_delay > 0:
                delay = random.uniform(self.min_delay, self.max_delay)
                time.sleep(delay)

            headers = {'User-Agent': self.user_agent}
            if self.proxy_iterator:
                current_proxy = next(self.proxy_iterator)
                self.session.proxies = {'http': current_proxy, 'https': current_proxy}
            else:
                self.session.proxies = {}
            if self.random_user_agent:
                headers['User-Agent'] = random.choice(self.USER_AGENTS)

            if self.show_requests and not self.quiet:
                self._display_request_info("GET", url, headers)

            # Store request info
            with self.lock:
                self.scraped_data["requests"].append({
                    "url": url,
                    "method": "GET",
                    "request_headers": dict(headers), # Convert to dict for JSON serialization
                    "request_body": None # For GET requests
                })

            response = self.session.get(url, timeout=10, allow_redirects=True, headers=headers)
            response.raise_for_status()

            # Store response info
            with self.lock:
                # Find the corresponding request entry and update it with response details
                # This assumes requests are processed in order, which they are in this single-threaded part
                # For multi-threaded, a more robust matching mechanism might be needed, but for now, last entry is fine.
                if self.scraped_data["requests"] and self.scraped_data["requests"][-1]["url"] == url:
                    self.scraped_data["requests"][-1].update({
                        "response_status_code": response.status_code,
                        "response_reason": response.reason,
                        "response_headers": dict(response.headers),
                        "response_body_snippet": response.text[:500] if response.text else "" # Store first 500 chars
                    })
                else:
                    # Fallback if for some reason the last request doesn't match (shouldn't happen with current logic)
                    self.scraped_data["requests"].append({
                        "url": url,
                        "method": "GET",
                        "request_headers": dict(headers),
                        "request_body": None,
                        "response_status_code": response.status_code,
                        "response_reason": response.reason,
                        "response_headers": dict(response.headers),
                        "response_body_snippet": response.text[:500] if response.text else ""
                    })

            if self.show_requests and not self.quiet:
                self._display_response_info(response)

        except requests.exceptions.RequestException as e:
            print(f"{Colors.RED}Could not fetch {url}: {e}{Colors.ENDC}")
            return

        soup = BeautifulSoup(response.content, 'html.parser')
        base_url = response.url

        # Resolve and store IP address
        with self.lock:
            if base_url not in self.scraped_data["ip_info"]:
                try:
                    hostname = urlparse(base_url).hostname
                    if hostname:
                        ipv4_addresses = []
                        ipv6_addresses = []
                        addr_info = socket.getaddrinfo(hostname, None)
                        for family, _, _, _, sockaddr in addr_info:
                            if family == socket.AF_INET:
                                ipv4_addresses.append(sockaddr[0])
                            elif family == socket.AF_INET6:
                                ipv6_addresses.append(sockaddr[0])
                        self.scraped_data["ip_info"][base_url] = {
                            "hostname": hostname,
                            "ipv4": list(set(ipv4_addresses)),
                            "ipv6": list(set(ipv6_addresses)),
                            "dns_records": {}
                        }

                        if self.dns_records and hostname:
                            for rtype in self.dns_records:
                                try:
                                    answers = dns.resolver.resolve(hostname, rtype)
                                    self.scraped_data["ip_info"][base_url]["dns_records"][rtype] = [str(rdata) for rdata in answers]
                                except (dns.resolver.NoAnswer, dns.resolver.NXDOMAIN, dns.exception.Timeout):
                                    if self.verbose and not self.quiet:
                                        print(f"  {Colors.YELLOW}No {rtype} record found for {hostname}{Colors.ENDC}")
                                except Exception as e:
                                    if self.verbose and not self.quiet:
                                        print(f"  {Colors.RED}Error fetching {rtype} for {hostname}: {e}{Colors.ENDC}")

                        if self.verbose and not self.quiet:
                            if ipv4_addresses:
                                print(f"  {Colors.BLUE}IPv4 for {hostname}: {', '.join(list(set(ipv4_addresses)))}{Colors.ENDC}")
                            if ipv6_addresses:
                                print(f"  {Colors.BLUE}IPv6 for {hostname}: {', '.join(list(set(ipv6_addresses)))}{Colors.ENDC}")
                except socket.gaierror as e:
                    if self.verbose and not self.quiet:
                        print(f"  {Colors.YELLOW}Could not resolve IP for {hostname}: {e}{Colors.ENDC}")

            # Display IP, DNS, and robots.txt info for the main URL once
            if url == self.start_url and not self.main_url_info_displayed:
                print(f"\n{Colors.MAGENTA}--- Main URL Information ---{Colors.ENDC}")
                info = self.scraped_data["ip_info"].get(self.start_url, {})

                print(f"  - URL: {self.start_url}")
                if info.get("hostname"):
                    print(f"    Hostname: {info["hostname"]}")
                if info.get("ipv4"):
                    print(f"    IPv4: {', '.join(info["ipv4"])}")
                if info.get("ipv6"):
                    print(f"    IPv6: {', '.join(info["ipv6"])}")
                if self.verbose:
                    print(f"    DEBUG: Raw dns_records: {info.get("dns_records")}")
                if info.get("dns_records"):
                    print(f"    DNS Records:")
                    for rtype, records in info["dns_records"].items():
                        print(f"      {rtype}: {', '.join(records)}")

                print(f"{Colors.MAGENTA}---------------------------{Colors.ENDC}")
                self.main_url_info_displayed = True

        # --- Extract Information ---
        links = {urljoin(base_url, a['href']) for a in soup.find_all('a', href=True)}
        emails = set(re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", response.text))
        images = {urljoin(base_url, img['src']) for img in soup.find_all('img', src=True)}

        if self.verbose:
            if links:
                print(f"  {Colors.GREEN}Links found: {len(links)}{Colors.ENDC}")
                for link in links:
                    self._print_link(link, indent="    ")
            if emails:
                print(f"  {Colors.GREEN}Emails found: {len(emails)}{Colors.ENDC}")
                for email in emails:
                    print(f"    - {email}")
            if images:
                print(f"  {Colors.GREEN}Images found: {len(images)}{Colors.ENDC}")
                for image in images:
                    print(f"    - {image}")

        # --- Store Data ---
        with self.lock:
            self.scraped_data["links"].update(links)
            self.scraped_data["emails"].update(emails)
            self.scraped_data["images"].update(images)

        # --- Handle File Downloads ---
        if self.output_dir and (self.extensions or self.download_all_extensions):
            for link in links:
                if self.download_all_extensions and '.' in link.split('/')[-1]: # Check if it has a file extension
                    self.download_file(link)
                    with self.lock:
                        self.scraped_data["files"].add(link)
                elif self.extensions and any(link.endswith(ext) for ext in self.extensions):
                    self.download_file(link)
                    with self.lock:
                        self.scraped_data["files"].add(link)


        # --- Add new links to queue ---
        if current_depth < self.depth:
            for link in links:
                if self.is_valid_url(link):
                    with self.lock:
                        if link not in self.visited:
                            self.visited.add(link)
                            self.queue.put((link, current_depth + 1))

    def download_file(self, url):
        if not self.output_dir:
            return

        try:
            response = self.session.get(url, timeout=10, stream=True)
            response.raise_for_status()

            filename = os.path.join(self.output_dir, url.split('/')[-1])

            with open(filename, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
            print(f"{Colors.GREEN}Downloaded: {url}{Colors.ENDC}")

        except requests.exceptions.RequestException as e:
            print(f"{Colors.RED}Could not download {url}: {e}{Colors.ENDC}")


    def is_valid_url(self, url):
        parsed_url = urlparse(url)
        if not all([parsed_url.scheme in ['http', 'https'], parsed_url.netloc]):
            return False
        if self.same_domain and parsed_url.netloc != self.domain:
            return False
        return True

    def _print_link(self, link, indent="  "):
        if '.' in link.split('/')[-1]:
            print(f"{indent}- {Colors.BOLD}{Colors.ORANGE}{link}{Colors.ENDC}")
        else:
            print(f"{indent}- {link}")


    def run(self):
        if self.output_dir:
            os.makedirs(self.output_dir, exist_ok=True)

        print(f"{Colors.GREEN}Starting crawler...{Colors.ENDC}")
        self._start_spinner()
        with ThreadPoolExecutor(max_workers=self.workers) as executor:
            for _ in range(self.workers):
                executor.submit(self._worker)

        self.queue.join()
        self._stop_spinner()
        print(f"{Colors.GREEN}Crawling complete.{Colors.ENDC}")

        if self.output_file: # Only check for output_file
            self.save_results()
        else:
            self.print_results()

    def print_results(self):
        print(f"\n{Colors.MAGENTA}--- Scraping Summary ---{Colors.ENDC}")
        for key, data in self.scraped_data.items():
            if key == 'links':
                print(f"{Colors.YELLOW}{key.upper()}:{Colors.ENDC} {len(data)}")
                for item in data:
                    self._print_link(item)
            elif key in ['emails', 'images', 'files']:
                print(f"{Colors.YELLOW}{key.upper()}:{Colors.ENDC} {len(data)}")
                for item in data:
                    print(f"  - {item}")
            elif key == 'robots_txt_content':
                if self.show_robots and data:
                    print(f"\n{Colors.YELLOW}ROBOTS_TXT_CONTENT:{Colors.ENDC} {len(data)}")
                    for url, content in data.items():
                        print(f"  - {url}:")
                        print(f"    ---\n{content}\n---")
            elif key == 'ip_info':
                if data:
                    print(f"\n{Colors.YELLOW}IP_INFO:{Colors.ENDC} {len(data)}")
                    for url, info in data.items():
                        print(f"  - {url}")
                        if info.get("hostname"):
                            print(f"    Hostname: {info["hostname"]}")
                        if info.get("ipv4"):
                            print(f"    IPv4: {', '.join(info["ipv4"])}")
                        if info.get("ipv6"):
                            print(f"    IPv6: {', '.join(info["ipv6"])}")
                        if info.get("dns_records"):
                            print(f"    DNS Records:")
                            for rtype, records in info["dns_records"].items():
                                print(f"      {rtype}: {', '.join(records)}")
            elif key == 'requests':
                if data and self.show_requests:
                    print(f"\n{Colors.YELLOW}HTTP REQUESTS/RESPONSES:{Colors.ENDC} {len(data)}")
                    for req_res_info in data:
                        print(f"  - URL: {req_res_info['url']}")
                        print(f"    Method: {req_res_info['method']}")
                        print(f"    Request Headers:")
                        for h_key, h_val in req_res_info['request_headers'].items():
                            print(f"      {h_key}: {h_val}")
                        if req_res_info['request_body']:
                            print(f"    Request Body: {req_res_info['request_body']}")

                        if 'response_status_code' in req_res_info:
                            print(f"    Response Status: {req_res_info['response_status_code']} {req_res_info['response_reason']}")
                            print(f"    Response Headers:")
                            for h_key, h_val in req_res_info['response_headers'].items():
                                print(f"      {h_key}: {h_val}")
                            if req_res_info['response_body_snippet']:
                                print(f"    Response Body Snippet: {req_res_info['response_body_snippet']}...")
                        print("-" * 20)
        print(f"\n{Colors.MAGENTA}-----------------------{Colors.ENDC}")

    def save_results(self):
        if self.output_format == 'json':
            self._save_as_json()
        elif self.output_format == 'xml':
            self._save_as_xml()
        elif self.output_format == 'csv':
            self._save_as_csv()
        elif self.output_format == 'html':
            self._save_as_html()
        elif self.output_format == 'cef':
            self._save_as_cef()
        else: # Default to JSON if format is not specified but output_file is
            self._save_as_json()

    def _save_as_json(self):
        if not self.output_file:
            print(f"{Colors.RED}Error: Output file name not specified for JSON format.{Colors.ENDC}")
            return

        filepath = os.path.join(self.output_dir, self.output_file) if self.output_dir else self.output_file

        # Convert sets to lists for JSON serialization
        data_to_save = {key: list(value) if isinstance(value, set) else value for key, value in self.scraped_data.items()}

        with open(filepath, 'w') as f:
            json.dump(data_to_save, f, indent=4)
        print(f"{Colors.GREEN}Results saved in JSON format to {filepath}{Colors.ENDC}")

    def _save_as_xml(self):
        if not self.output_file:
            print(f"{Colors.RED}Error: Output file name not specified for XML format.{Colors.ENDC}")
            return

        filepath = os.path.join(self.output_dir, self.output_file) if self.output_dir else self.output_file

        root = ET.Element("scraped_data")
        for key, value in self.scraped_data.items():
            if isinstance(value, set):
                parent = ET.SubElement(root, key)
                for item in value:
                    ET.SubElement(parent, "item").text = str(item)
            elif isinstance(value, dict):
                parent = ET.SubElement(root, key)
                for sub_key, sub_value in value.items():
                    ET.SubElement(parent, sub_key).text = str(sub_value)
            elif key == 'requests':
                parent = ET.SubElement(root, key)
                for req_res_info in value:
                    request_element = ET.SubElement(parent, "request_response")
                    ET.SubElement(request_element, "url").text = req_res_info['url']
                    ET.SubElement(request_element, "method").text = req_res_info['method']

                    req_headers_element = ET.SubElement(request_element, "request_headers")
                    for h_key, h_val in req_res_info['request_headers'].items():
                        ET.SubElement(req_headers_element, h_key.replace('-', '')).text = h_val
                    if req_res_info['request_body']:
                        ET.SubElement(request_element, "request_body").text = req_res_info['request_body']

                    if 'response_status_code' in req_res_info:
                        ET.SubElement(request_element, "response_status_code").text = str(req_res_info['response_status_code'])
                        ET.SubElement(request_element, "response_reason").text = req_res_info['response_reason']
                        res_headers_element = ET.SubElement(request_element, "response_headers")
                        for h_key, h_val in req_res_info['response_headers'].items():
                            ET.SubElement(res_headers_element, h_key.replace('-', '')).text = h_val
                        if req_res_info['response_body_snippet']:
                            ET.SubElement(request_element, "response_body_snippet").text = req_res_info['response_body_snippet']

        tree = ET.ElementTree(root)
        tree.write(filepath)
        print(f"{Colors.GREEN}Results saved in XML format to {filepath}{Colors.ENDC}")

    def _save_as_csv(self):
        if not self.output_file:
            print(f"{Colors.RED}Error: Output file name not specified for CSV format.{Colors.ENDC}")
            return

        filepath = os.path.join(self.output_dir, self.output_file) if self.output_dir else self.output_file

        with open(filepath, 'w', newline='') as f:
            writer = csv.writer(f)
            for key, value in self.scraped_data.items():
                if isinstance(value, set):
                    writer.writerow([key] + list(value))
                elif isinstance(value, dict):
                    # Handle ip_info and robots_txt_content dictionaries
                    if key == 'ip_info':
                        writer.writerow(['IP_INFO'])
                        for url, info in value.items():
                            writer.writerow([url, 'hostname', info.get('hostname', '')])
                            writer.writerow([url, 'ipv4', ', '.join(info.get('ipv4', []))])
                            writer.writerow([url, 'ipv6', ', '.join(info.get('ipv6', []))])
                            if info.get('dns_records'):
                                for rtype, records in info['dns_records'].items():
                                    writer.writerow([url, f'dns_{rtype}', ', '.join(records)])
                    elif key == 'robots_txt_content':
                        writer.writerow(['ROBOTS_TXT_CONTENT'])
                        for url, content in value.items():
                            writer.writerow([url, content])
                    else:
                        # For other dictionaries, write key-value pairs
                        for sub_key, sub_value in value.items():
                            writer.writerow([key, sub_key, sub_value])
                elif key == 'requests':
                    writer.writerow(['REQUESTS_AND_RESPONSES'])
                    writer.writerow(['URL', 'METHOD', 'REQUEST_HEADERS', 'REQUEST_BODY', 'RESPONSE_STATUS', 'RESPONSE_REASON', 'RESPONSE_HEADERS', 'RESPONSE_BODY_SNIPPET'])
                    for req_res_info in value:
                        req_headers_str = '; '.join([f'{h_key}: {h_val}' for h_key, h_val in req_res_info['request_headers'].items()])
                        req_body_str = req_res_info['request_body'] if req_res_info['request_body'] else ''

                        res_status = f"{req_res_info['response_status_code']} {req_res_info['response_reason']}" if 'response_status_code' in req_res_info else ''
                        res_headers_str = '; '.join([f'{h_key}: {h_val}' for h_key, h_val in req_res_info['response_headers'].items()]) if 'response_headers' in req_res_info else ''
                        res_body_snippet = req_res_info['response_body_snippet'] if 'response_body_snippet' in req_res_info else ''

                        writer.writerow([
                            req_res_info['url'],
                            req_res_info['method'],
                            req_headers_str,
                            req_body_str,
                            res_status,
                            res_headers_str,
                            res_body_snippet
                        ])
                else:
                    writer.writerow([key, value])
        print(f"{Colors.GREEN}Results saved in CSV format to {filepath}{Colors.ENDC}")
    def _save_as_html(self):
        if not self.output_file:
            print(f"{Colors.RED}Error: Output file name not specified for HTML format.{Colors.ENDC}")
            return

        filepath = os.path.join(self.output_dir, self.output_file) if self.output_dir else self.output_file

        with open(filepath, 'w') as f:
            f.write("<html><head><title>Scraped Data</title></head><body>")
            for key, value in self.scraped_data.items():
                f.write(f"<h1>{key.upper()}</h1>")
                if isinstance(value, set):
                    f.write("<ul>")
                    for item in value:
                        f.write(f"<li>{item}</li>")
                    f.write("</ul>")
                elif isinstance(value, dict):
                    f.write("<ul>")
                    for sub_key, sub_value in value.items():
                        f.write(f"<li><b>{sub_key}</b>: {sub_value}</li>")
                    f.write("</ul>")
                elif key == 'requests':
                    f.write("<h2>HTTP Requests and Responses</h2>")
                    f.write("<ul>")
                    for req_res_info in value:
                        f.write("<li>")
                        f.write(f"<b>URL:</b> {req_res_info['url']}<br>")
                        f.write(f"<b>Method:</b> {req_res_info['method']}<br>")
                        f.write("<b>Request Headers:</b><br>")
                        f.write("<ul>")
                        for h_key, h_val in req_res_info['request_headers'].items():
                            f.write(f"<li>{h_key}: {h_val}</li>")
                        f.write("</ul>")
                        if req_res_info['request_body']:
                            f.write(f"<b>Request Body:</b> {req_res_info['request_body']}<br>")

                        if 'response_status_code' in req_res_info:
                            f.write(f"<b>Response Status:</b> {req_res_info['response_status_code']} {req_res_info['response_reason']}<br>")
                            f.write("<b>Response Headers:</b><br>")
                            f.write("<ul>")
                            for h_key, h_val in req_res_info['response_headers'].items():
                                f.write(f"<li>{h_key}: {h_val}</li>")
                            f.write("</ul>")
                            if req_res_info['response_body_snippet']:
                                f.write(f"<b>Response Body Snippet:</b> {req_res_info['response_body_snippet']}...<br>")
                        f.write("</li><hr>")
                    f.write("</ul>")
            f.write("</body></html>")
        print(f"{Colors.GREEN}Results saved in HTML format to {filepath}{Colors.ENDC}")

    def _save_as_cef(self):
        if not self.output_file:
            print(f"{Colors.RED}Error: Output file name not specified for CEF format.{Colors.ENDC}")
            return

        filepath = os.path.join(self.output_dir, self.output_file) if self.output_dir else self.output_file

        with open(filepath, 'w') as f:
            for link in self.scraped_data.get('links', []):
                cef_log = f"CEF:0|GeminiCrawler|Crawler|1.0|100|Scraped Link|1|dvc={self.domain} dst={link}"
                f.write(cef_log + '\n')
        print(f"{Colors.GREEN}Results saved in CEF format to {filepath}{Colors.ENDC}")


    def _spinner_task(self):
        spinner_chars = ['-', '\\', '|', '/']
        while self.spinner_active:
            for char in spinner_chars:
                with self.lock:
                    links_count = len(self.scraped_data["links"])
                    emails_count = len(self.scraped_data["emails"])
                    files_count = len(self.scraped_data["files"])

                    # Calculate progress
                    total_urls = self.crawled_count + self.queue.qsize()
                    if total_urls == 0:
                        progress = 0
                    else:
                        progress = (self.crawled_count / total_urls) * 100

                sys.stdout.write(f'\r{Colors.BOLD}{Colors.WHITE}{char} Crawling... {Colors.ENDC}'
                                 f'{Colors.BLUE}Links: {Colors.GREEN}{links_count}{Colors.ENDC}, '
                                 f'{Colors.CYAN}Emails: {Colors.GREEN}{emails_count}{Colors.ENDC}, '
                                 f'{Colors.GRAY}Files: {Colors.GREEN}{files_count}{Colors.ENDC} '
                                 f'{Colors.BOLD}{Colors.YELLOW}{progress:.2f}%{Colors.ENDC}   ')
                sys.stdout.flush()
                time.sleep(0.1)
                if not self.spinner_active:
                    break

    def _start_spinner(self):
        if self.quiet:
            self.spinner_active = True
            self.spinner_thread = threading.Thread(target=self._spinner_task)
            self.spinner_thread.daemon = True
            self.spinner_thread.start()

    def _stop_spinner(self):
        if self.quiet and self.spinner_active:
            self.spinner_active = False
            self.spinner_thread.join()
            sys.stdout.write('\r' + ' ' * 20 + '\r') # Clear spinner line
            sys.stdout.flush()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=f"{Colors.BOLD}{Colors.GREEN} A Fast Powerful Scraper/Crawler That Provides Everything You Need To Make Your Specific Scan Produce Results You Can Trust.{Colors.ENDC}", formatter_class=CustomHelpFormatter)
    parser.add_argument("url", help="")
    parser.add_argument("-d", "--depth", type=int, default=1, help="Maximum crawl depth (default: 1).")
    parser.add_argument("-w", "--workers", type=int, default=10, help="Number of worker threads (default: 10).")
    parser.add_argument("-od", "--output", dest="output_dir", default=None, help="Directory to save downloaded files (default: None).")
    parser.add_argument("-of", "--output-file", default=None, help="Specify the output file name. Will save in the format specified by --format (default: None).")
    parser.add_argument("-a", "--all-domains", dest='same_domain', action='store_false', help="Allow crawling to different domains (default: only same domain).")
    parser.add_argument("-e", "--extensions", nargs='*', default=None, help="List of file extensions to download (e.g., .pdf .jpg .png) or 'all' to download all files with extensions (default: None).")
    parser.add_argument("-f", "--format", choices=['json', 'xml', 'csv', 'html', 'cef'], default=None, help="Output format (json, xml, csv, html, cef) (default: None).")
    parser.add_argument("-ua", "--user-agent", dest="user_agent", default='GeminiCrawler/1.0', help="Set a custom User-Agent string (default: GeminiCrawler/1.0).")
    parser.add_argument("-rua", "--random-user-agent", action='store_true', help="Use a random user agent for each request (default: False).")
    parser.add_argument("-p", "--proxy", default=None, help="Specify a proxy (e.g., http://host:port or socks5://host:port).")
    parser.add_argument("-pf", "--proxy-file", default=None, help="Path to a file containing a list of proxies (one per line).")
    parser.add_argument("-rh", "--referer", default=None, help="Set a custom Referer header.")
    parser.add_argument("-mnd", "--min-delay", type=float, default=0, help="Minimum delay in seconds between requests (default: 0).")
    parser.add_argument("-mxd", "--max-delay", type=float, default=0, help="Maximum delay in seconds between requests (default: 0).")
    parser.add_argument("-dns", "--dns-records", nargs='*', default=None, help="List of DNS record types to fetch (e.g., A AAAA CNAME MX NS TXT SOA) or 'ALL' for common types. If the flag is used without values, a message will be displayed.")
    parser.add_argument("-nr", "--no-robots", action='store_true', help="Ignore robots.txt rules (default: False).")
    parser.add_argument("-sr", "--show-robots", action='store_true', help="Display the content of robots.txt files (default: False).")
    parser.add_argument("-req", "--show-requests", action='store_true', help="Display detailed HTTP/HTTPS request information (Request Line, Headers, Body).")

    parser.add_argument("-v", "--verbose", action='store_true', help="Enable verbose output (default: False).")
    parser.add_argument("-q", "--quiet", action='store_true', help="Suppress most output and show a progress spinner (overrides --verbose).")

    parser.set_defaults(same_domain=True)
    try:
        args = parser.parse_args()
    except SystemExit as e:
        # argparse already prints its error and usage message before exiting.
        # We just need to exit with the correct code.
        sys.exit(e.code)



    formatted_args = []
    for key, value in vars(args).items():
        formatted_args.append(f"{key}={Colors.BOLD}{Colors.CYAN}{repr(value)}{Colors.YELLOW}")
    print(f"{Colors.YELLOW}Namespace({', '.join(formatted_args)}){Colors.ENDC}")

    crawler = RobustCrawler(
        start_url=args.url,
        depth=args.depth,
        workers=args.workers,
        same_domain=args.same_domain,
        extensions=args.extensions,
        user_agent=args.user_agent,
        no_robots=args.no_robots,
        output_dir=args.output_dir,
        verbose=args.verbose,
        output_format=args.format,
        random_user_agent=args.random_user_agent,
        output_file=args.output_file,
        proxy=args.proxy,
        referer=args.referer,
        min_delay=args.min_delay,
        max_delay=args.max_delay,
        proxy_file=args.proxy_file,
        dns_records=args.dns_records,
        show_robots=args.show_robots,
        quiet=args.quiet,
        show_requests=args.show_requests
    )
    try:
        crawler.run()
    except KeyboardInterrupt:
        print(f"\n{Colors.RED}Crawling Stopped ...{Colors.ENDC}")
        if crawler.output_file: # Only check for output_file
            crawler.save_results()
        try:
            sys.exit(0)
        except SystemExit:
            os._exit(0)
