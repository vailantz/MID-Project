declare variable $parish external := "Santa Maria Maior";
declare variable $category external := "monument";

<directory>{
  for $p in /culturalCatalogue/place[@category = $category]
  where normalize-space($p/location/parish) = $parish
  order by normalize-space($p/name), string($p/@id)
  return <entry id="{string($p/@id)}">{
    $p/name, $p/location/address, $p/contact
  }</entry>
}</directory>
