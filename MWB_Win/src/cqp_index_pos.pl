#!/usr/bin/perl

# """
# @author: hugodumoulin
# Modifié par @JcharlesDS
# """

use strict;
use warnings;
use IPC::Open2;

# Chemin vers le registre (obligatoirement fourni par l'environnement)
my $registry = $ENV{'CORPUS_REGISTRY_PATH'} || die "CORPUS_REGISTRY_PATH manquant\n";

# "count A by pos" trie toutes les occurrences : plusieurs minutes sur un grand corpus.
# "group" donne les mêmes fréquences en quelques secondes.
# -c : mode prévu pour les programmes, sans invite dans la sortie.
my $marker = '-::-EOL-::-';    # réponse de CQP à la commande .EOL.
open2(my $out, my $in, 'cqp', '-c', '-r', $registry) or die "Impossible de lancer CQP";
print $in "MERGED;\nA = [pos=\".*\"];\n.EOL.;\ngroup A match pos;\n.EOL.;\nexit;\n";
close $in;

my %count;
my $markers = 0;
while (my $line = <$out>) {
    $line =~ s/[\r\n]+\z//;
    if ($line eq $marker) { $markers++; next; }
    next if $markers != 1;
    my @fields = split /\t/, $line;
    die "Réponse CQP inattendue : $line\n" if @fields < 2 || $fields[-1] !~ /^\d+$/;
    $count{$fields[-2]} += $fields[-1];
}
die "CQP s'est arrêté avant la fin du comptage\n" if $markers < 2;

# Même format et même ordre que "count" (une valeur unique y est notée [#n]).
my $position = 0;
for my $value (sort { $count{$b} <=> $count{$a} || $a cmp $b } keys %count) {
    my $last = $position + $count{$value} - 1;
    my $range = $count{$value} > 1 ? "#$position-#$last" : "#$position";
    print "$count{$value}\t$value  [$range]\n";
    $position = $last + 1;
}
