#!/usr/bin/env bash
# Steps of the GitHub Action. See action.yml for the variables.
set -euo pipefail

report="$(mktemp)"
marker="<!-- agent-regression-gate: ${CASES} -->"

if [[ -z "${CANDIDATE}" ]]; then
  if [[ -z "${AGENT}" ]]; then
    echo "::error::Set either candidate or agent."
    exit 2
  fi
  CANDIDATE="$(mktemp -d)/candidate.jsonl"
  regression-gate run --agent "${AGENT}" --cases "${CASES}" --trials "${TRIALS}" --out "${CANDIDATE}"
fi
echo "candidate=${CANDIDATE}" >> "${GITHUB_OUTPUT}"

code=0
regression-gate compare "${BASELINE}" "${CANDIDATE}" --cases "${CASES}" \
  --margin "${MARGIN}" --alpha "${ALPHA}" --out "${report}" || code=$?
case "${code}" in
  0) decision=pass ;;
  1) decision=regression ;;
  3) decision=inconclusive ;;
  *) echo "::error::The gate could not compare the traces."; exit "${code}" ;;
esac
echo "decision=${decision}" >> "${GITHUB_OUTPUT}"
cat "${report}" >> "${GITHUB_STEP_SUMMARY}"

if [[ "${COMMENT}" == "true" && -n "${PR_NUMBER}" ]]; then
  body="$(printf '%s\n%s' "${marker}" "$(cat "${report}")")"
  api="repos/${GITHUB_REPOSITORY}/issues"
  # Update the earlier comment instead of adding one with every push.
  if ! {
    old="$(MARKER="${marker}" gh api --paginate "${api}/${PR_NUMBER}/comments" \
      --jq '.[] | select(.body | startswith(env.MARKER)) | .id' | head -n 1)" &&
    if [[ -n "${old}" ]]; then
      gh api --silent -X PATCH "${api}/comments/${old}" -f body="${body}"
    else
      gh api --silent "${api}/${PR_NUMBER}/comments" -f body="${body}"
    fi
  }; then
    echo "::warning::Could not comment. The job needs 'pull-requests: write', which pull requests from forks do not get. The report is in the job summary."
  fi
fi

if [[ "${decision}" == regression ]]; then
  echo "::error::The agent got worse. See the job summary."
  exit 1
elif [[ "${decision}" == inconclusive ]]; then
  echo "::warning::Too little data to decide. The report says how many trials would settle it."
  if [[ "${FAIL_ON_INCONCLUSIVE}" == "true" ]]; then exit 3; fi
fi
