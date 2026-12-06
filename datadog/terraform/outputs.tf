output "ssh_bruteforce_monitor_name" {
  value       = datadog_monitor.ssh_bruteforce.name
  description = "Nom du moniteur de force brute SSH."
}
