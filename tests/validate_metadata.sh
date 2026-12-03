#!/bin/sh
# Validate the metadata files of one built version (run inside its directory).
# Versions are pinned so a validator release cannot change the result silently.
#   --offline  skip `mlcroissant load`, which downloads from the record's file
#              URLs: used on stamped files before upload, while those URLs
#              do not resolve yet
set -eu
offline=false
if [ "${1:-}" = "--offline" ]; then offline=true; fi
uvx --quiet check-jsonschema@0.39.0 --schemafile https://datapackage.org/profiles/2.0/datapackage.json datapackage.json
uvx --quiet frictionless@5.21.0 validate --resource-name catalog datapackage.json
if [ -f not_archived.csv ]; then uvx --quiet frictionless@5.21.0 validate --resource-name not-archived datapackage.json; fi
uvx --quiet --from mlcroissant==1.1.1 mlcroissant validate --jsonld croissant.json
[ "$offline" = true ] || uvx --quiet --from mlcroissant==1.1.1 mlcroissant load --jsonld croissant.json --record_set catalog --num_records 100000 > /dev/null
if [ "$offline" = false ] && [ -f not_archived.csv ]; then uvx --quiet --from mlcroissant==1.1.1 mlcroissant load --jsonld croissant.json --record_set not_archived --num_records 100000 > /dev/null; fi
uvx --quiet cffconvert@2.0.0 --validate -i CITATION.cff
echo "metadata valid"
