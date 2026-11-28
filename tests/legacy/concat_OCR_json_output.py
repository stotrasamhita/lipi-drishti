#!/bin/python3
import sys
import json

for fname in sys.argv[1:]:
    with open(fname, 'r') as json_file:
        content = json.load(json_file)
        print('\n\n### %s' % fname)
        try:
            print(content['responses'][0]['fullTextAnnotation']['text'])
        except Exception as e:
            sys.stderr.write('Error in %s!\n' % fname)
        print ('\n###\n\n')