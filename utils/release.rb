#!/usr/bin/env ruby
require "json"
require "open3"

# 1. Fetch existing GitHub releases
stdout, stderr, status = Open3.capture3("gh", "release", "list", "--limit", "1000", "--json", "tagName")

if !status.success?
  abort "Error: Failed to fetch releases from GitHub. Make sure 'gh' is installed and authenticated.\n#{stderr}"
end

releases = JSON.parse(stdout)

# 2. Extract numeric versions matching v1, v2, ..., v99, v100
numbers = releases.filter_map do |release|
  tag = release["tagName"]
  match = tag.match(/\Av(\d+)\z/)

  if match
    match[1].to_i
  end
end

if numbers.empty?
  latest_num = nil
  latest_tag = nil
  next_num = 1
else
  latest_num = numbers.max
  latest_tag = "v#{latest_num}"
  next_num = latest_num + 1
end

next_tag = "v#{next_num}"

# 3. Verify HEAD has new commits since the last vN release
if !latest_tag.nil?
  head_sha, _, _ = Open3.capture3("git", "rev-parse", "HEAD")
  latest_sha, _, latest_status = Open3.capture3("git", "rev-parse", "#{latest_tag}^{commit}")

  if latest_status.success? && head_sha.strip == latest_sha.strip
    abort "Error: No new commits since #{latest_tag}."
  end
end

# 4. Verify the tag does not already exist locally
existing_tag, _, _ = Open3.capture3("git", "tag", "-l", next_tag)

if !existing_tag.strip.empty?
  abort "Error: Git tag '#{next_tag}' already exists locally."
end

# 5. Confirm before releasing (skip with -y or --yes)
if latest_tag.nil?
  puts "No existing vN releases found."
else
  puts "Latest release: #{latest_tag}"
end

puts "Next release:   #{next_tag}"

auto_yes = ARGV.include?("-y") || ARGV.include?("--yes")

if !auto_yes
  print "Create and publish release #{next_tag}? (y/N): "
  answer = STDIN.gets&.strip&.downcase

  if answer != "y" && answer != "yes"
    abort "Aborted."
  end
end

# 6. Create and push the Git tag
puts "Creating tag #{next_tag} at current commit..."

if !system("git", "tag", next_tag)
  abort "Error: Failed to create git tag '#{next_tag}'."
end

puts "Pushing tag #{next_tag} to origin..."

if !system("git", "push", "origin", next_tag)
  abort "Error: Failed to push tag '#{next_tag}' to origin."
end

# 7. Create GitHub Release
puts "Creating GitHub Release for #{next_tag}..."

gh_cmd = ["gh", "release", "create", next_tag, "--title", next_tag, "--generate-notes"]

if !latest_tag.nil?
  gh_cmd.push("--notes-start-tag", latest_tag)
end

if system(*gh_cmd)
  puts "Successfully created GitHub release: #{next_tag}"
else
  abort "Error: Failed to create GitHub release for '#{next_tag}'."
end