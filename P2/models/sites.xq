<sites>{
  for $p in db:get('lisbon')/culturalCatalogue/place
  return <row>{
    $p/@id, $p/@category, $p/name, $p/location/(parish,latitude,longitude), $p/contact/telephone
  }</row>
}</sites>
