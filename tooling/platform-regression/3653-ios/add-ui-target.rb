# Only invoked in a disposable CI checkout *after* the historical app's normal
# simulator build. Does not modify the checked-in production project or targets.
require 'xcodeproj'
project = Xcodeproj::Project.open(ARGV.fetch(0))
runner = project.targets.find { |target| target.name == 'Runner' }
raise 'Missing Runner' unless runner
name = 'Composer3653UITests'
raise 'Unexpected existing composer target' if project.targets.any? { |target| target.name == name }
ui = project.new_target(:ui_test_bundle, name, :ios, '17.0', project.products_group, :swift)
group = project.main_group.new_group(name, name)
source = group.new_file('Composer3653Tests.swift')
ui.add_file_references([source])
ui.add_dependency(runner)
attributes = project.root_object.attributes
attributes['TargetAttributes'] ||= {}
attributes['TargetAttributes'][ui.uuid] ||= {}
attributes['TargetAttributes'][ui.uuid]['TestTargetID'] = runner.uuid
ui.build_configurations.each do |config|
  config.build_settings['TEST_TARGET_NAME'] = 'Runner'
  config.build_settings['PRODUCT_BUNDLE_IDENTIFIER'] = 'io.github.ccch1mneyyy.dshgo.Composer3653UITests'
  # Xcodeproj does not provide PRODUCT_NAME for a UI-test target in this
  # project's configurations; an empty name makes the linker output be the
  # .xctest wrapper itself. Set this target's own actual executable basename.
  config.build_settings['PRODUCT_NAME'] = name
  config.build_settings['USES_XCTRUNNER'] = 'YES'
  config.build_settings['SUPPORTED_PLATFORMS'] = 'iphonesimulator'
  config.build_settings['CURRENT_PROJECT_VERSION'] = '1'
  config.build_settings['MARKETING_VERSION'] = '1.0'
  config.build_settings['GENERATE_INFOPLIST_FILE'] = 'YES'
  config.build_settings['SWIFT_VERSION'] = '5.0'
  config.build_settings['CODE_SIGNING_ALLOWED'] = 'NO'
  config.build_settings['TARGETED_DEVICE_FAMILY'] = '1'
end
# Preserve Flutter Runner's existing scheme (including its required preaction)
# but write a separate CI-only scheme. Only the isolated new UI target is tested.
scheme = Xcodeproj::XCScheme.new(File.join(ARGV.fetch(0), 'xcshareddata/xcschemes/Runner.xcscheme'))
# This disposable scheme should name exactly one test bundle. Runner's normal
# scheme and its existing unit/phone-test configuration remain untouched.
testables = scheme.doc.elements['Scheme/TestAction/Testables']
testables.get_elements('TestableReference').each { |entry| testables.delete_element(entry) }
scheme.add_build_target(ui, false)
scheme.add_test_target(ui)
scheme.save_as(ARGV.fetch(0), name, true)
project.save
