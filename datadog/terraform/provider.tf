provider "datadog" {
  # Site US5. Le provider lit DD_API_KEY et DD_APP_KEY dans l'environnement.
  # Doppler : doppler run -- terraform plan
  api_url = "https://api.us5.datadoghq.com/"
}
