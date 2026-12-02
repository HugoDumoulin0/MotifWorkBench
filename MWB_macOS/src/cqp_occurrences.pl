#!/usr/bin/perl
use strict;
use warnings;
use IPC::Open2;

my $registry = $ENV{CORPUS_REGISTRY_PATH} or die "CORPUS_REGISTRY_PATH manquant\n";
my ($pattern) = @ARGV;
my $pid = open2(my $out, my $in, 'cqp', '-r', $registry, '-f', '-');
print {$in} "MERGED;\nA = $pattern;\nsize A;\n";
print {$in} "tabulate A match, matchend, match text_id, match .. matchend word;\n";
close $in;
while (my $line = <$out>) { print $line; }
close $out;
waitpid($pid, 0);
exit($? == 0 ? 0 : 1);
