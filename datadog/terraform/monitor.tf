locals {
  ssh_bruteforce = jsondecode(file("${path.module}/../monitors/ssh-bruteforce.json"))
}

resource "datadog_monitor" "ssh_bruteforce" {
  name     = local.ssh_bruteforce.name
  type     = local.ssh_bruteforce.type
  query    = local.ssh_bruteforce.query
  message  = local.ssh_bruteforce.message
  tags     = local.ssh_bruteforce.tags
  priority = local.ssh_bruteforce.priority

  monitor_thresholds {
    critical = local.ssh_bruteforce.options.thresholds.critical
  }

  notify_no_data      = local.ssh_bruteforce.options.notify_no_data
  evaluation_delay    = local.ssh_bruteforce.options.evaluation_delay
  include_tags        = local.ssh_bruteforce.options.include_tags
  renotify_interval   = local.ssh_bruteforce.options.renotify_interval
  require_full_window = local.ssh_bruteforce.options.require_full_window
}
