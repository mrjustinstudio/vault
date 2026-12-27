#!/usr/bin/env bash
# Says whether the Test workflow should build the Docker image, as
# "build=yes" or "build=no" in $GITHUB_OUTPUT (or on screen when run by hand).
#
# Run by hand (workflow_dispatch), always. On a push or a pull request,
# only when it changed what goes into the image (the server, the web app but
# not its tests, the Dockerfile, .dockerignore) or how it's checked (this
# script, test.yml). Anything else, never.
#
# Needs EVENT; for a push BEFORE (the commit before the push), for a pull
# request PR (its number); and GH_TOKEN with GitHub's own GITHUB_REPOSITORY
# and GITHUB_SHA. FILES (one path a line) stands in for the changed files
# when testing this script.
set -u

IMAGE='^(\.github/workflows/test\.yml|\.github/scripts/image_changed\.sh|Dockerfile|\.dockerignore|backend/pyproject\.toml|backend/thevault/|frontend/(package(-lock)?\.json|index\.html|vite\.config\.js|public/|src/))'
TESTS='\.test\.jsx?$|test-setup\.js$'

build=no
case "${EVENT:-}" in
  workflow_dispatch)
    build=yes
    ;;
  push|pull_request)
    if [ -n "${FILES+set}" ]; then
      files=$FILES
    elif [ "$EVENT" = pull_request ]; then
      if ! files=$(gh api --paginate "repos/$GITHUB_REPOSITORY/pulls/$PR/files" --jq '.[].filename'); then
        echo "Couldn't tell what the pull request changed, so the image gets checked."
        files=Dockerfile
      fi
    elif ! files=$(gh api "repos/$GITHUB_REPOSITORY/compare/$BEFORE...$GITHUB_SHA" --jq '.files[].filename'); then
      echo "Couldn't tell what the push changed, so the image gets checked."
      files=Dockerfile
    fi
    printf 'Changed:\n%s\n' "$files"
    if printf '%s\n' "$files" | grep -Ev "$TESTS" | grep -Eq "$IMAGE"; then
      build=yes
    fi
    ;;
esac

echo "Build the Docker image: $build"
echo "build=$build" >> "${GITHUB_OUTPUT:-/dev/stdout}"
