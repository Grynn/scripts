#!/usr/bin/env python
import sys
import os
import json

def print_table(rows):
    # Calculate the maximum length of each column
    max_lengths = {}
    for row in rows:
        for key, value in row.items():
            max_lengths[key] = max(max_lengths.get(key, 0), len(str(value)))

    # Print the table header
    header = "|"
    separator = "+"
    for key, length in max_lengths.items():
        header += f" {key:<{length}} |"
        separator += f"-{'-' * length}-+"
    print(separator)
    print(header)
    print(separator)

    # Print the table rows
    for row in rows:
        row_str = "|"
        for key, length in max_lengths.items():
            value = row.get(key, "")
            row_str += f" {value:<{length}} |"
        print(row_str)
        print(separator)

def main():
    # run ip --json address list and parse the output
    cmd = "ip --json address list"
    result = os.popen(cmd).read()    
    data = json.loads(result)

    rows = []
    for interface in data:
        for addr in interface['addr_info']:
            rows.append({"interface": interface['ifname'], "ip": f"{addr['local']}/{addr['prefixlen']}", "scope": addr['scope']})

    rows.sort(key=lambda x: x['scope'])

    # Call the print_table function with the rows    
    print_table(rows)
    

if __name__ == "__main__":
    main()
